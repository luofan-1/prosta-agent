"""Problem bank storage: taxonomy + JSON hash shards + knowledge-point index.

Layout under problems/:
  taxonomy.json     chapters and knowledge points (sections)
  manifest.json     version, shard_count, next_id, updated_at, shard stats
  kp_index.json     knowledge_point -> [question_id, ...]
  shards/q_NN.json  hash shards of questions (about 150 questions each)

Everything is loaded lazily on first use; writes update the affected shard,
the index file and manifest atomically.
"""

import datetime
import json
import os
import re
import threading
import zlib

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROBLEMS_DIR = os.path.join(BASE_DIR, "problems")
TAXONOMY_FILE = os.path.join(PROBLEMS_DIR, "taxonomy.json")
MANIFEST_FILE = os.path.join(PROBLEMS_DIR, "manifest.json")
KP_INDEX_FILE = os.path.join(PROBLEMS_DIR, "kp_index.json")
SHARDS_DIR = os.path.join(PROBLEMS_DIR, "shards")

QUESTION_TYPES = [
    "single_choice",
    "multiple_choice",
    "true_false",
    "fill_blank",
    "short_answer",
]
DEFAULT_SHARD_COUNT = 12
SHARD_FILENAME = "q_{index:02d}.json"

_lock = threading.RLock()
_loaded = False
_taxonomy = None
_manifest = None
_kp_index = None
_shards = None
_kp_title = {}
_kp_chapter = {}
_chapter_kps = {}
_chapter_info = {}


def _now():
    return datetime.datetime.now().isoformat(timespec="seconds")


def _write_json(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
        f.write("\n")
    os.replace(tmp, path)


def _read_json(path, default=None):
    if not os.path.exists(path):
        return default
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def _shard_name(bucket):
    return SHARD_FILENAME.format(index=bucket)


def _bucket(question_id, shard_count):
    return zlib.crc32(str(question_id).encode("utf-8")) % shard_count


def _build_taxonomy_maps(taxonomy):
    global _kp_title, _kp_chapter, _chapter_kps, _chapter_info
    _kp_title = {}
    _kp_chapter = {}
    _chapter_kps = {}
    _chapter_info = {}
    for ch in taxonomy.get("chapters", []):
        cid = ch.get("chapter_id")
        _chapter_info[cid] = ch
        kps = []
        for kp in ch.get("knowledge_points", []):
            kid = kp.get("id")
            if not kid:
                continue
            _kp_title[kid] = kp.get("title", "")
            _kp_chapter[kid] = cid
            kps.append(kid)
        _chapter_kps[cid] = kps


def _ensure_loaded():
    global _loaded, _taxonomy, _manifest, _kp_index, _shards
    with _lock:
        if _loaded:
            return
        _taxonomy = _read_json(TAXONOMY_FILE, {"version": 2, "chapters": []})
        _build_taxonomy_maps(_taxonomy)
        _manifest = _read_json(
            MANIFEST_FILE,
            {
                "version": 2,
                "shard_count": DEFAULT_SHARD_COUNT,
                "next_id": 1,
                "updated_at": _now(),
                "shards": {},
            },
        )
        _kp_index = _read_json(KP_INDEX_FILE, {})
        shard_count = max(1, int(_manifest.get("shard_count") or DEFAULT_SHARD_COUNT))
        _shards = {}
        for bucket in range(shard_count):
            data = _read_json(
                os.path.join(SHARDS_DIR, _shard_name(bucket)),
                {"version": 2, "shard": bucket, "questions": []},
            )
            _shards[bucket] = data.get("questions", [])
        _loaded = True


def reload():
    """Force a lazy reload on next access (used after migration)."""
    global _loaded
    with _lock:
        _loaded = False


def taxonomy():
    _ensure_loaded()
    return _taxonomy


def chapters():
    _ensure_loaded()
    return _taxonomy.get("chapters", [])


def chapter_ids():
    _ensure_loaded()
    return [ch.get("chapter_id") for ch in _taxonomy.get("chapters", [])]


def chapter_exists(chapter_id):
    _ensure_loaded()
    return chapter_id in _chapter_kps


def chapter_info(chapter_id):
    _ensure_loaded()
    return _chapter_info.get(chapter_id)


def knowledge_point_ids():
    _ensure_loaded()
    return list(_kp_title.keys())


def knowledge_point_exists(kp_id):
    _ensure_loaded()
    return kp_id in _kp_title


def knowledge_point_title(kp_id):
    _ensure_loaded()
    return _kp_title.get(kp_id)


def chapter_for_kp(kp_id):
    _ensure_loaded()
    return _kp_chapter.get(kp_id)


def kps_for_chapter(chapter_id):
    _ensure_loaded()
    return list(_chapter_kps.get(chapter_id, []))


def chapters_for_kps(kps):
    _ensure_loaded()
    out = []
    for kp in kps or []:
        cid = _kp_chapter.get(kp)
        if cid and cid not in out:
            out.append(cid)
    return out


def _all_questions():
    _ensure_loaded()
    out = []
    for bucket in sorted(_shards):
        out.extend(_shards[bucket])
    return out


def _find_bucket(question_id):
    _ensure_loaded()
    shard_count = max(1, int(_manifest.get("shard_count") or DEFAULT_SHARD_COUNT))
    return _bucket(question_id, shard_count)


def _find_in_shard(question_id):
    bucket = _find_bucket(question_id)
    for q in _shards.get(bucket, []):
        if q.get("id") == question_id:
            return bucket, q
    return bucket, None


def _enrich(question, include_deleted=False):
    item = dict(question)
    kps = list(item.get("knowledge_points") or [])
    item["knowledge_points"] = kps
    item["knowledge_point_titles"] = [_kp_title.get(kp, "") for kp in kps]
    cids = []
    for kp in kps:
        cid = _kp_chapter.get(kp)
        if cid and cid not in cids:
            cids.append(cid)
    item["chapter_ids"] = cids
    chapters_detail = []
    for cid in cids:
        ch = _chapter_info.get(cid) or {}
        chapters_detail.append({
            "chapter_id": cid,
            "number": ch.get("number"),
            "title": ch.get("title", ""),
        })
    item["chapters"] = chapters_detail
    if not include_deleted:
        item.pop("deleted", None)
    return item


def _normalize_kps(knowledge_points):
    if isinstance(knowledge_points, str):
        knowledge_points = [p.strip() for p in knowledge_points.split(",") if p.strip()]
    if not isinstance(knowledge_points, (list, tuple)):
        raise ValueError("knowledge_points must be a non-empty list of knowledge point ids")
    out = []
    for kp in knowledge_points:
        if not isinstance(kp, str) or not kp.strip():
            raise ValueError("knowledge_points must contain non-empty strings")
        kp = kp.strip()
        if not knowledge_point_exists(kp):
            raise ValueError(f"unknown knowledge point: {kp}")
        if kp not in out:
            out.append(kp)
    if not out:
        raise ValueError("knowledge_points must contain at least one knowledge point")
    if len(out) > 6:
        raise ValueError("too many knowledge points (max 6)")
    return out


def get_question(question_id, include_deleted=True):
    with _lock:
        _ensure_loaded()
        _, q = _find_in_shard(question_id)
        if q is None:
            return None
        if not include_deleted and q.get("deleted"):
            return None
        return _enrich(q, include_deleted=include_deleted)


def query_questions(
    chapter_id=None,
    knowledge_points=None,
    problem_type=None,
    difficulty=None,
    query=None,
    include_deleted=False,
):
    with _lock:
        _ensure_loaded()
        if chapter_id and chapter_id != "all" and not chapter_exists(chapter_id):
            raise ValueError(f"unknown chapter_id: {chapter_id}")
        if problem_type and problem_type not in QUESTION_TYPES:
            raise ValueError(f"invalid type: {problem_type}")
        if difficulty is not None:
            if isinstance(difficulty, bool) or not isinstance(difficulty, int) or not 1 <= difficulty <= 5:
                raise ValueError("difficulty must be an integer 1-5")
        kp_filter = set()
        if knowledge_points:
            if isinstance(knowledge_points, str):
                knowledge_points = [p.strip() for p in knowledge_points.split(",") if p.strip()]
            for kp in knowledge_points:
                if not knowledge_point_exists(kp):
                    raise ValueError(f"unknown knowledge_point: {kp}")
                kp_filter.add(kp)
        chapter_kp_set = None
        if chapter_id and chapter_id != "all":
            chapter_kp_set = set(kps_for_chapter(chapter_id))
        needle = (query or "").strip().lower()
        out = []
        for q in _all_questions():
            if q.get("deleted") and not include_deleted:
                continue
            kps = q.get("knowledge_points") or []
            if chapter_kp_set is not None and not (set(kps) & chapter_kp_set):
                continue
            if kp_filter and not (set(kps) & kp_filter):
                continue
            if problem_type and q.get("type") != problem_type:
                continue
            if difficulty is not None and q.get("difficulty") != difficulty:
                continue
            if needle:
                hay = " ".join(
                    str(q.get(k) or "")
                    for k in ("id", "prompt", "analysis", "answer")
                )
                hay += " " + " ".join(kp for kp in kps)
                hay += " " + " ".join(_kp_title.get(kp, "") for kp in kps)
                if needle not in hay.lower():
                    continue
            out.append(_enrich(q, include_deleted=include_deleted))
        return out


def taxonomy_payload():
    with _lock:
        _ensure_loaded()
        all_q = [q for q in _all_questions() if not q.get("deleted")]
        kp_counts = {}
        for q in all_q:
            for kp in q.get("knowledge_points") or []:
                kp_counts[kp] = kp_counts.get(kp, 0) + 1
        chapters_out = []
        for ch in _taxonomy.get("chapters", []):
            kps = []
            ch_total = 0
            for kp in ch.get("knowledge_points", []):
                kid = kp.get("id")
                count = kp_counts.get(kid, 0)
                ch_total += count
                kps.append({
                    "id": kid,
                    "title": kp.get("title", ""),
                    "aliases": kp.get("aliases", []),
                    "count": count,
                })
            chapters_out.append({
                "chapter_id": ch.get("chapter_id"),
                "number": ch.get("number"),
                "title": ch.get("title", ""),
                "question_count": ch_total,
                "knowledge_points": kps,
            })
        return {
            "title": _taxonomy.get("title", "概率论与数理统计题库"),
            "version": _taxonomy.get("version", 2),
            "updated_at": _manifest.get("updated_at") or _taxonomy.get("updated_at"),
            "total": len(all_q),
            "chapters": chapters_out,
        }


def _validate_question_fields(
    knowledge_points, problem_type, difficulty, prompt, answer, options, analysis
):
    kps = _normalize_kps(knowledge_points)
    if problem_type not in QUESTION_TYPES:
        raise ValueError(f"invalid type: {problem_type}; expected one of {QUESTION_TYPES}")
    if (
        not isinstance(difficulty, int)
        or isinstance(difficulty, bool)
        or not 1 <= difficulty <= 5
    ):
        raise ValueError("difficulty must be an integer from 1 to 5")
    if not isinstance(prompt, str) or not prompt.strip():
        raise ValueError("prompt must be a non-empty string")
    if analysis is None:
        analysis = ""
    if not isinstance(analysis, str):
        raise ValueError("analysis must be a string")
    if problem_type in ("single_choice", "multiple_choice"):
        if not isinstance(options, dict) or len(options) < 2:
            raise ValueError(f"{problem_type} requires options with at least 2 choices")
        if not all(isinstance(k, str) and isinstance(v, str) for k, v in options.items()):
            raise ValueError("options must map string keys to string texts")
        option_keys = set(options)
        if problem_type == "single_choice":
            if not isinstance(answer, str) or answer not in option_keys:
                raise ValueError("single_choice answer must be one of the option keys")
        else:
            if (
                not isinstance(answer, list)
                or not answer
                or any(a not in option_keys for a in answer)
            ):
                raise ValueError(
                    "multiple_choice answer must be a non-empty list of option keys"
                )
    else:
        options = None
        if problem_type == "true_false":
            if not isinstance(answer, bool):
                raise ValueError("true_false answer must be a boolean")
        elif problem_type == "fill_blank":
            if isinstance(answer, str):
                if not answer.strip():
                    raise ValueError("fill_blank answer must not be empty")
            elif isinstance(answer, list):
                if not answer or not all(isinstance(a, str) and a.strip() for a in answer):
                    raise ValueError("fill_blank answer list must contain non-empty strings")
            else:
                raise ValueError("fill_blank answer must be a string or list of strings")
        elif problem_type == "short_answer":
            if not isinstance(answer, str) or not answer.strip():
                raise ValueError("short_answer answer must be a non-empty string")
    return kps, options, analysis


def _write_shard(bucket):
    with _lock:
        data = {
            "version": 2,
            "shard": bucket,
            "questions": _shards.get(bucket, []),
        }
        _write_json(os.path.join(SHARDS_DIR, _shard_name(bucket)), data)
        shards_meta = _manifest.setdefault("shards", {})
        shards_meta[str(bucket)] = len(_shards.get(bucket, []))


def _save_kp_index():
    with _lock:
        data = {}
        for kp in sorted(_kp_title):
            data[kp] = []
        for bucket in sorted(_shards):
            for q in _shards[bucket]:
                if q.get("deleted"):
                    continue
                for kp in q.get("knowledge_points") or []:
                    data.setdefault(kp, []).append(q.get("id"))
        _kp_index = data
        _write_json(KP_INDEX_FILE, data)


def _save_manifest():
    with _lock:
        _manifest["updated_at"] = _now()
        _write_json(MANIFEST_FILE, _manifest)


def _next_question_id():
    with _lock:
        n = max(1, int(_manifest.get("next_id") or 1))
        existing = {q.get("id") for q in _all_questions()}
        while True:
            qid = f"q{n:05d}"
            n += 1
            if qid not in existing:
                _manifest["next_id"] = n
                return qid


def add_question(
    knowledge_points,
    type,
    difficulty,
    prompt,
    answer,
    options=None,
    analysis="",
    topic=None,
):
    with _lock:
        _ensure_loaded()
        kps, options, analysis = _validate_question_fields(
            knowledge_points, type, difficulty, prompt, answer, options, analysis
        )
        qid = _next_question_id()
        now = _now()
        new_q = {
            "id": qid,
            "knowledge_points": kps,
            "type": type,
            "difficulty": difficulty,
            "prompt": prompt,
            "answer": answer,
            "analysis": analysis,
            "stats": {"attempts": 0, "correct": 0, "last_attempt_at": None},
            "deleted": False,
            "created_at": now,
            "updated_at": now,
            "source_file": None,
            "source": None,
        }
        if options is not None:
            new_q["options"] = options
        if topic:
            new_q["topic"] = topic
        bucket = _find_bucket(qid)
        _shards.setdefault(bucket, []).append(new_q)
        _write_shard(bucket)
        _save_kp_index()
        _save_manifest()
        return _enrich(new_q)


def update_question_stats(question_id, correct, now_str=None):
    with _lock:
        _ensure_loaded()
        bucket, q = _find_in_shard(question_id)
        if q is None:
            raise ValueError(f"unknown problem_id: {question_id}")
        stats = q.setdefault(
            "stats", {"attempts": 0, "correct": 0, "last_attempt_at": None}
        )
        stats["attempts"] = stats.get("attempts", 0) + 1
        if correct:
            stats["correct"] = stats.get("correct", 0) + 1
        stats["last_attempt_at"] = now_str or _now()
        q["stats"] = stats
        _write_shard(bucket)
        return q


def delete_question(question_id):
    with _lock:
        _ensure_loaded()
        bucket, q = _find_in_shard(question_id)
        if q is None:
            raise ValueError(f"unknown problem_id: {question_id}")
        q["deleted"] = True
        q["updated_at"] = _now()
        _write_shard(bucket)
        _save_kp_index()
        _save_manifest()
        return q


def reset_all_stats():
    with _lock:
        _ensure_loaded()
        zero = {"attempts": 0, "correct": 0, "last_attempt_at": None}
        buckets = set()
        for bucket, questions in _shards.items():
            for q in questions:
                q["stats"] = dict(zero)
                buckets.add(bucket)
        for bucket in sorted(buckets):
            _write_shard(bucket)
        _save_manifest()


def write_bank(taxonomy_data, questions, shard_count=None):
    """Write a fresh bank (used by the migration script)."""
    global _taxonomy, _manifest, _kp_index, _shards, _loaded
    shard_count = int(shard_count or DEFAULT_SHARD_COUNT)
    os.makedirs(SHARDS_DIR, exist_ok=True)
    _taxonomy = taxonomy_data
    _build_taxonomy_maps(_taxonomy)
    shards = {b: [] for b in range(shard_count)}
    for q in questions:
        b = _bucket(q["id"], shard_count)
        shards[b].append(q)
    _manifest = {
        "version": 2,
        "shard_count": shard_count,
        "next_id": 1,
        "updated_at": _now(),
        "shards": {str(b): len(shards[b]) for b in range(shard_count)},
    }
    for b in range(shard_count):
        _write_json(
            os.path.join(SHARDS_DIR, _shard_name(b)),
            {"version": 2, "shard": b, "questions": shards[b]},
        )
    _shards = shards
    _kp_index = {}
    _save_kp_index()
    _save_manifest()
    _write_json(
        TAXONOMY_FILE,
        {**_taxonomy, "updated_at": _now()},
    )
    _taxonomy = _read_json(TAXONOMY_FILE)
    _build_taxonomy_maps(_taxonomy)
    _loaded = True
