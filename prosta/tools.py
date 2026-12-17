import datetime
import html
import json
import os
import random
import re
import urllib.error
import urllib.parse
import urllib.request

from . import conversations, feedback, feedback_config as cfg, problem_bank as bank


BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROBLEMS_DIR = os.path.join(BASE_DIR, "problems")
STATE_FILE = os.path.join(BASE_DIR, "state", "mastery.json")
QUESTION_TYPES = [
    "single_choice",
    "multiple_choice",
    "true_false",
    "fill_blank",
    "short_answer",
]

UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36"
)

tool_list = [
    {
        "type": "function",
        "function": {
            "name": "web_search",
            "description": "Search the web and return top results (title, url, snippet). Use web_fetch to read a result page.",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "The search query."},
                    "max_results": {
                        "type": "integer",
                        "description": "Maximum number of results to return, default 5.",
                    },
                },
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "web_fetch",
            "description": "Fetch a web page and return its readable text (truncated).",
            "parameters": {
                "type": "object",
                "properties": {
                    "url": {"type": "string", "description": "The http/https URL to fetch."},
                    "max_chars": {
                        "type": "integer",
                        "description": "Maximum characters of text to return, default 4000.",
                    },
                },
                "required": ["url"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "read_pdf",
            "description": "Read an attached PDF cached for this request. Returns extracted text by default; set render=true to render pages as images for vision (scanned pages, figures, or garbled formulas). Always call this before answering questions about an attached PDF.",
            "parameters": {
                "type": "object",
                "properties": {
                    "filename": {
                        "type": "string",
                        "description": "PDF attachment filename, e.g. 'paper.pdf'.",
                    },
                    "pages": {
                        "description": "1-based page numbers to read, e.g. [1, 2] or '3-5'. Omit for default pages.",
                    },
                    "render": {
                        "type": "boolean",
                        "description": "If true, render the selected pages as images instead of extracting text, default false.",
                    },
                },
                "required": ["filename"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_problem",
            "description": "Draw problem(s) from the local problem bank. Returns JSON with full problem objects (id, knowledge_points, chapter_ids, type, difficulty, prompt, options, answer, analysis, stats). If difficulty is omitted, picks a suitable difficulty from chapter mastery and prefers unseen / previously wrong questions.",
            "parameters": {
                "type": "object",
                "properties": {
                    "chapter_id": {
                        "type": "string",
                        "description": "Chapter id, e.g. 'ch01'. Matches questions having any knowledge point in this chapter. Optional.",
                    },
                    "knowledge_points": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "Knowledge point ids (section ids like '1.2'); matches questions with any of them. Optional.",
                    },
                    "difficulty": {
                        "type": "integer",
                        "description": "Difficulty 1-5. Optional.",
                    },
                    "type": {
                        "type": "string",
                        "enum": QUESTION_TYPES,
                        "description": "Question type filter. Optional.",
                    },
                    "exclude_ids": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "Problem ids to exclude. Optional.",
                    },
                    "count": {
                        "type": "integer",
                        "description": "How many problems to draw, default 1.",
                    },
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "add_problem",
            "description": "Add a new problem to the local problem bank (validates, assigns id, updates shard and knowledge point index). Supports single_choice, multiple_choice, true_false, fill_blank, short_answer. A question may belong to 1-4 knowledge points.",
            "parameters": {
                "type": "object",
                "properties": {
                    "knowledge_points": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "1-4 knowledge point ids (section ids like '1.2', '2.1') that this question tests; first is the primary one.",
                    },
                    "type": {
                        "type": "string",
                        "enum": QUESTION_TYPES,
                        "description": "Question type.",
                    },
                    "difficulty": {
                        "type": "integer",
                        "description": "Difficulty 1-5.",
                    },
                    "prompt": {
                        "type": "string",
                        "description": "Question stem, LaTeX allowed ($...$ / $$...$$).",
                    },
                    "options": {
                        "type": "object",
                        "additionalProperties": {"type": "string"},
                        "description": "Choices map like {'A': ..., 'B': ...}; required for choice types, omit for others.",
                    },
                    "answer": {
                        "description": "single_choice: option key string; multiple_choice: list of option keys; true_false: boolean; fill_blank: string or list of strings; short_answer: reference answer string.",
                    },
                    "analysis": {
                        "type": "string",
                        "description": "Solution/explanation, optional.",
                    },
                    "topic": {
                        "type": "string",
                        "description": "Optional topic label.",
                    },
                },
                "required": [
                    "knowledge_points",
                    "type",
                    "difficulty",
                    "prompt",
                    "answer",
                ],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_mastery",
            "description": "Read chapter mastery state (S 0-100, n attempts, last_attempt_at). Omit chapter_id to get all chapters.",
            "parameters": {
                "type": "object",
                "properties": {
                    "chapter_id": {"type": "string", "description": "Chapter id, e.g. 'ch01'. Optional."},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_guidance",
            "description": "Decide the next tutoring action using feedback_system: returns action (let_try / minimal_hint / step_hints / key_steps / give_answer), estimated success probability p, required thinking time, and target difficulty.",
            "parameters": {
                "type": "object",
                "properties": {
                    "chapter_id": {"type": "string", "description": "Chapter id, e.g. 'ch01'."},
                    "difficulty": {"type": "integer", "description": "Problem difficulty 1-5."},
                    "t": {
                        "type": "number",
                        "description": "Seconds the student has spent on this problem, default 0.",
                    },
                    "ask": {
                        "type": "boolean",
                        "description": "True if the student is asking for help/hint, default true.",
                    },
                    "insist": {
                        "type": "boolean",
                        "description": "True if the student insists on getting the answer, default false.",
                    },
                    "stalled": {
                        "type": "boolean",
                        "description": "True if the student is still stuck after a previous hint or first timeout; a timeout then gives the answer, default false.",
                    },
                },
                "required": ["chapter_id", "difficulty"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "record_attempt",
            "description": "Record a student attempt: updates problem stats and mastery S/n for every chapter touched by its knowledge points via feedback_system. Returns updated S, deltas, hint penalty and repeated flag.",
            "parameters": {
                "type": "object",
                "properties": {
                    "problem_id": {"type": "string", "description": "Problem id, e.g. 'ch01-q0001' or 'q00001'."},
                    "outcome": {
                        "type": "string",
                        "enum": ["correct", "wrong", "answer", "timeout_answer"],
                        "description": "correct / wrong (not seen answer) / answer (saw answer or gave up) / timeout_answer.",
                    },
                    "t": {"type": "number", "description": "Seconds spent on this problem."},
                    "hints": {
                        "type": "integer",
                        "description": f"Total hints used on this problem so far (0-{cfg.MAX_HINTS}), default 0.",
                    },
                },
                "required": ["problem_id", "outcome", "t"],
            },
        },
    },
]


def _clean(text):
    return html.unescape(re.sub(r"<[^>]+>", "", text)).strip()


def web_search(query, max_results=5):
    api_key = os.getenv("PROSTA_SEARCH_API_KEY")
    if not api_key:
        raise RuntimeError("SEARCH_API_KEY is not set")
    count = max(1, min(int(max_results), 50))
    body = json.dumps({
        "query": query,
        "count": count,
        "summary": True,
        "freshness": "noLimit",
    }).encode("utf-8")
    req = urllib.request.Request(
        "https://api.bochaai.com/v1/web-search",
        data=body,
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", "replace")
        try:
            msg = json.loads(body).get("message") or body
        except ValueError:
            msg = body
        raise RuntimeError(f"bocha api HTTP {e.code}: {msg}")

    if data.get("code") != 200:
        raise RuntimeError(f"bocha api error: {data.get('code')} {data.get('msg')}")

    results = []
    pages = (data.get("data") or {}).get("webPages") or {}
    for item in (pages.get("value") or [])[:count]:
        title = item.get("name") or ""
        link = item.get("url") or ""
        snippet = (item.get("summary") or item.get("snippet") or "")[:300]
        results.append(f"{len(results) + 1}. {title}\n{link}\n{snippet}")
    return "\n\n".join(results) if results else "No results."


def _decode(raw, content_type):
    charset = None
    m = re.search(r"charset=([\w-]+)", content_type or "", re.I)
    if m:
        charset = m.group(1)
    if not charset:
        m = re.search(rb'<meta[^>]+charset=["\']?([\w-]+)', raw[:2000], re.I)
        if m:
            charset = m.group(1).decode("ascii", "ignore")
    for enc in (charset, "utf-8", "gb18030"):
        if not enc:
            continue
        try:
            return raw.decode(enc)
        except (LookupError, UnicodeDecodeError):
            continue
    return raw.decode("utf-8", "replace")


def _html_to_text(page):
    page = re.sub(r"<!--.*?-->", " ", page, flags=re.S)
    page = re.sub(
        r"<(script|style|noscript|svg)[^>]*>.*?</\1>", " ", page, flags=re.S | re.I
    )
    page = re.sub(
        r"</?(p|div|br|li|ul|ol|h[1-6]|tr|table|section|article|header|footer)\b[^>]*>",
        "\n",
        page,
        flags=re.I,
    )
    text = html.unescape(re.sub(r"<[^>]+>", " ", page))
    lines = [re.sub(r"\s+", " ", line).strip() for line in text.splitlines()]
    return "\n".join(line for line in lines if line)


def web_fetch(url, max_chars=4000):
    scheme = urllib.parse.urlparse(url).scheme.lower()
    if scheme not in ("http", "https"):
        raise ValueError("only http/https URLs are supported")
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": UA,
            "Accept": "text/html,application/xhtml+xml,text/plain;q=0.9,*/*;q=0.8",
        },
    )
    with urllib.request.urlopen(req, timeout=15) as resp:
        raw = resp.read(2_000_000)
        content_type = resp.headers.get("Content-Type", "")
        final_url = resp.geturl()

    if content_type and not re.search(r"\b(text/|html|xml|json)", content_type, re.I):
        return f"Unsupported content type: {content_type}"

    page = _decode(raw, content_type)
    title_m = re.search(r"<title[^>]*>(.*?)</title>", page, re.S | re.I)
    title = _clean(title_m.group(1)) if title_m else ""

    if re.search(r"html|xml", content_type, re.I) or "<html" in page[:1000].lower():
        text = _html_to_text(page)
    else:
        text = page.strip()
    if len(text) > max_chars:
        text = text[:max_chars] + "\n...[truncated]"

    header = f"Title: {title}\nURL: {final_url}" if title else f"URL: {final_url}"
    return header + "\n\n" + (text or "(empty page)")


def get_problem(
    chapter_id=None,
    knowledge_points=None,
    difficulty=None,
    type=None,
    exclude_ids=None,
    count=1,
):
    if chapter_id and not bank.chapter_exists(chapter_id):
        raise ValueError(f"unknown chapter_id: {chapter_id}")
    kp_list = knowledge_points
    if isinstance(kp_list, str):
        kp_list = [p.strip() for p in kp_list.split(",") if p.strip()]
    for kp in kp_list or []:
        if not bank.knowledge_point_exists(kp):
            raise ValueError(f"unknown knowledge_point: {kp}")

    if chapter_id:
        target_chapters = [chapter_id]
    elif kp_list:
        target_chapters = bank.chapters_for_kps(kp_list)
    else:
        target_chapters = bank.chapter_ids()

    if type is not None and type not in QUESTION_TYPES:
        raise ValueError(f"invalid type: {type}; expected one of {QUESTION_TYPES}")
    if difficulty is not None and (
        not isinstance(difficulty, int)
        or isinstance(difficulty, bool)
        or difficulty not in cfg.DIFFICULTIES
    ):
        raise ValueError(
            f"difficulty must be an integer {cfg.MIN_DIFFICULTY}-{cfg.MAX_DIFFICULTY}"
        )

    state = _load_state()
    chapters_state = state.get("chapters", {})
    exclude = set(exclude_ids or [])
    items = [
        q
        for q in bank.query_questions(
            chapter_id=chapter_id,
            knowledge_points=kp_list,
            problem_type=type,
            difficulty=difficulty,
        )
        if q.get("id") not in exclude
    ]
    if not items:
        raise ValueError("no matching problems in the problem bank")

    target_difficulties = {}
    for cid in target_chapters:
        st = chapters_state.get(cid) or {"S": cfg.INITIAL_MASTERY, "n": 0}
        target = difficulty or feedback.judge(
            st.get("S", cfg.INITIAL_MASTERY), st.get("n", 0)
        )["target_difficulty"]
        chapter_items = [
            q for q in items if cid in (q.get("chapter_ids") or [])
        ]
        if difficulty is None and chapter_items:
            diffs = sorted(
                {
                    q.get("difficulty")
                    for q in chapter_items
                    if isinstance(q.get("difficulty"), int)
                }
            )
            if diffs:
                target = min(diffs, key=lambda x: (abs(x - target), x))
        target_difficulties[cid] = target

    targets = set(target_difficulties.values())
    pool_target = [q for q in items if q.get("difficulty") in targets]
    pool = pool_target or items

    def _weight(problem):
        st = problem.get("stats") or {}
        attempts = st.get("attempts", 0) or 0
        correct = st.get("correct", 0) or 0
        wrong = max(0, attempts - correct)
        return (1.0 / (1 + attempts)) * (1 + (wrong / attempts if attempts else 1))

    n = max(1, min(int(count), 10))
    picked = []
    candidates = list(pool)
    while candidates and len(picked) < n:
        chosen = random.choices(
            candidates, weights=[_weight(q) for q in candidates]
        )[0]
        picked.append(chosen)
        candidates.remove(chosen)

    return json.dumps(
        {
            "count": len(picked),
            "target_difficulty": target_difficulties,
            "problems": picked,
        },
        ensure_ascii=False,
        indent=2,
    )


def add_problem(
    knowledge_points,
    type,
    difficulty,
    prompt,
    answer,
    options=None,
    analysis="",
    topic=None,
):
    question = bank.add_question(
        knowledge_points=knowledge_points,
        type=type,
        difficulty=difficulty,
        prompt=prompt,
        answer=answer,
        options=options,
        analysis=analysis,
        topic=topic,
    )
    return json.dumps(question, ensure_ascii=False, indent=2)


def _load_state():
    if not os.path.exists(STATE_FILE):
        return {"chapters": {}, "attempts": [], "hint_counts": {}}
    with open(STATE_FILE, encoding="utf-8") as f:
        return json.load(f)


def _save_state(state):
    os.makedirs(os.path.dirname(STATE_FILE), exist_ok=True)
    with open(STATE_FILE, "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False, indent=2)
        f.write("\n")


def get_mastery(chapter_id=None):
    state = _load_state()
    chapters_state = state.get("chapters", {})
    if chapter_id and not bank.chapter_exists(chapter_id):
        raise ValueError(f"unknown chapter_id: {chapter_id}")
    out = []
    for ch in bank.chapters():
        cid = ch.get("chapter_id")
        if chapter_id and cid != chapter_id:
            continue
        st = chapters_state.get(cid) or {}
        out.append({
            "chapter_id": cid,
            "title": ch.get("title", ""),
            "S": st.get("S", cfg.INITIAL_MASTERY),
            "n": st.get("n", 0),
            "last_attempt_at": st.get("last_attempt_at"),
        })
    return json.dumps({"chapters": out}, ensure_ascii=False, indent=2)


def get_guidance(chapter_id, difficulty, t=0, ask=True, insist=False, stalled=False):
    if not bank.chapter_exists(chapter_id):
        raise ValueError(f"unknown chapter_id: {chapter_id}")
    if (
        not isinstance(difficulty, int)
        or isinstance(difficulty, bool)
        or difficulty not in cfg.DIFFICULTIES
    ):
        raise ValueError(
            f"difficulty must be an integer {cfg.MIN_DIFFICULTY}-{cfg.MAX_DIFFICULTY}"
        )
    if not isinstance(t, (int, float)) or isinstance(t, bool) or t < 0:
        raise ValueError("t must be a non-negative number of seconds")
    state = _load_state()
    st = state.get("chapters", {}).get(chapter_id) or {
        "S": cfg.INITIAL_MASTERY,
        "n": 0,
    }
    result = feedback.judge(
        st.get("S", cfg.INITIAL_MASTERY),
        st.get("n", 0),
        difficulty,
        outcome=None,
        t=t,
        ask=bool(ask),
        insist=bool(insist),
        stalled=bool(stalled),
    )
    return json.dumps(
        {"chapter_id": chapter_id, **result}, ensure_ascii=False, indent=2
    )


def record_attempt(problem_id, outcome, t, hints=0):
    if outcome not in cfg.VALID_OUTCOMES:
        raise ValueError(
            f"invalid outcome; expected {' / '.join(cfg.VALID_OUTCOMES)}"
        )
    if not isinstance(t, (int, float)) or isinstance(t, bool) or t < 0:
        raise ValueError("t must be a non-negative number of seconds")
    if (
        not isinstance(hints, int)
        or isinstance(hints, bool)
        or not 0 <= hints <= cfg.MAX_HINTS
    ):
        raise ValueError(f"hints must be an integer from 0 to {cfg.MAX_HINTS}")

    problem = bank.get_question(problem_id, include_deleted=True)
    if problem is None:
        raise ValueError(f"unknown problem_id: {problem_id}")
    knowledge_points = problem.get("knowledge_points") or []
    chapter_ids = bank.chapters_for_kps(knowledge_points)
    if not chapter_ids:
        raise ValueError(f"problem has no valid knowledge points: {problem_id}")

    state = _load_state()
    state.setdefault("attempts", [])
    hint_counts = state.setdefault("hint_counts", {})
    chapters_state = state.setdefault("chapters", {})

    now = datetime.datetime.now()
    kp_set = set(knowledge_points)
    repeated = False
    for a in reversed(state["attempts"]):
        if a.get("problem_id") == problem_id:
            repeated = True
            break
        a_kps = set(a.get("knowledge_points") or [])
        if not a_kps and a.get("section_id"):
            a_kps = {a.get("section_id")}
        if kp_set & a_kps:
            try:
                prev = datetime.datetime.fromisoformat(a.get("time", ""))
            except ValueError:
                prev = None
            if (
                prev is not None
                and (now - prev).total_seconds() <= cfg.REPEATED_WINDOW_SECONDS
            ):
                repeated = True
                break

    prev_hints = int(hint_counts.get(problem_id, 0))
    total_hints = max(hints, prev_hints)
    new_hints = total_hints - prev_hints
    now_str = now.isoformat(timespec="seconds")

    masteries = []
    primary_result = None
    for cid in chapter_ids:
        st = chapters_state.setdefault(
            cid,
            {"S": cfg.INITIAL_MASTERY, "n": 0, "last_attempt_at": None},
        )
        result = feedback.judge(
            st.get("S", cfg.INITIAL_MASTERY),
            st.get("n", 0),
            problem.get("difficulty"),
            outcome=outcome,
            t=t,
            hints=total_hints,
            new_hints=new_hints,
            repeated=repeated,
        )
        st["S"] = result["S_after"]
        st["n"] = result["n_after"]
        st["last_attempt_at"] = now_str
        masteries.append({
            "chapter_id": cid,
            "S": st["S"],
            "n": st["n"],
            "last_attempt_at": now_str,
            **result,
        })
        if primary_result is None:
            primary_result = result

    if outcome == "wrong":
        if total_hints:
            hint_counts[problem_id] = total_hints
        else:
            hint_counts.pop(problem_id, None)
    else:
        hint_counts.pop(problem_id, None)

    state["attempts"].append({
        "time": now_str,
        "problem_id": problem_id,
        "knowledge_points": knowledge_points,
        "chapter_ids": chapter_ids,
        "difficulty": problem.get("difficulty"),
        "outcome": outcome,
        "t": t,
        "hints": total_hints,
        "repeated": repeated,
        "S_before": {
            m["chapter_id"]: m["S_before"] for m in masteries
        },
        "S_after": {
            m["chapter_id"]: m["S_after"] for m in masteries
        },
    })
    _save_state(state)
    bank.update_question_stats(problem_id, outcome == "correct", now_str)

    primary_cid = chapter_ids[0]
    primary_st = chapters_state[primary_cid]
    return json.dumps(
        {
            "problem_id": problem_id,
            "knowledge_points": knowledge_points,
            "chapter_ids": chapter_ids,
            "chapter_id": primary_cid,
            "total_hints": total_hints,
            "mastery": {
                "S": primary_st["S"],
                "n": primary_st["n"],
                "last_attempt_at": now_str,
            },
            "masteries": masteries,
            **primary_result,
        },
        ensure_ascii=False,
        indent=2,
    )


PDF_TEXT_MAX_CHARS = 20000
PDF_RENDER_MAX_PAGES = 10


def read_pdf(filename, pages=None, render=False, context=None):
    pdfs = (context or {}).get("pdfs") or {}
    name = os.path.basename(str(filename or "").strip())
    info = pdfs.get(name)
    if info is None:
        for key, value in pdfs.items():
            if key.lower() == name.lower():
                name, info = key, value
                break
    if info is None:
        available = ", ".join(sorted(pdfs)) or "none"
        raise ValueError(
            f"unknown PDF '{filename}'; available PDFs for this request: {available}"
        )
    path = info["path"]
    page_count = int(info.get("page_count") or 0)
    if render:
        selected = conversations.normalize_pdf_pages(
            pages, page_count, default_pages=5
        )
        if not selected:
            raise ValueError(f"invalid pages for {name} (1-{page_count})")
        selected = selected[:PDF_RENDER_MAX_PAGES]
        rendered = conversations._render_pdf_pages(path, pages=selected)
        if not rendered:
            raise RuntimeError(f"failed to render {name} pages {selected}")
        rendered_pages = [page_no for page_no, _ in rendered]
        context.setdefault("images", []).extend(
            {"path": png, "label": f"{name} p{page_no}"}
            for page_no, png in rendered
        )
        context.setdefault("reads", []).append({
            "name": name,
            "pages": rendered_pages,
            "render": True,
        })
        nums = ", ".join(str(page_no) for page_no in rendered_pages)
        return (
            f"Rendered pages {nums} of {name} as images; "
            "they are attached in the next message for vision."
        )
    max_page = min(page_count, 50) if page_count else 50
    selected = conversations.normalize_pdf_pages(
        pages, max_page, default_pages=max_page
    )
    if not selected:
        raise ValueError(f"invalid pages for {name} (1-{page_count})")
    page_parts, empty = conversations.pdf_page_text(path, selected)
    context.setdefault("reads", []).append({
        "name": name,
        "pages": selected,
        "render": False,
    })
    chunks = []
    total = 0
    for page_no, text in page_parts:
        chunk = f"[page {page_no}]\n{text}"
        if total + len(chunk) > PDF_TEXT_MAX_CHARS:
            if chunks:
                chunks.append("...[PDF 内容过长，已截断]")
            break
        chunks.append(chunk)
        total += len(chunk)
    page_list = ", ".join(str(page_no) for page_no in selected)
    if not chunks:
        return (
            f"No extractable text on pages {page_list} of {name}; "
            "call read_pdf with render=true to view them as images."
        )
    out = [f"Text from {name} (pages {page_list}):\n" + "\n\n".join(chunks)]
    if empty:
        nums = ", ".join(str(page_no) for page_no in empty)
        out.append(
            f"Pages {nums} have no extractable text; "
            "call read_pdf with render=true to view them as images."
        )
    return "\n\n".join(out)


def call_tool(name, arguments, context=None):
    tools = {
        "web_search": web_search,
        "web_fetch": web_fetch,
        "get_problem": get_problem,
        "add_problem": add_problem,
        "get_mastery": get_mastery,
        "get_guidance": get_guidance,
        "record_attempt": record_attempt,
    }
    if name not in tools and name != "read_pdf":
        return f"Unknown tool: {name}"
    arguments = arguments or {}
    try:
        if name == "read_pdf":
            return read_pdf(context=context, **arguments)
        return tools[name](**arguments)
    except TypeError as exc:
        return f"{name} error: bad arguments ({exc})"
    except Exception as exc:
        return f"{name} error: {exc}"
