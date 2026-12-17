import json
import datetime
import logging
import os
import queue
import threading

from dotenv import load_dotenv
from flask import Flask, jsonify, render_template, request, send_from_directory

from prosta import ai, conversations, problem_bank as bank, reset_state

IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp"}
IMPORT_TOOLS = [
    t
    for t in ai.tool_list
    if t["function"]["name"] in ("add_problem", "read_pdf")
]
LOG_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "state", "logs")
logger = logging.getLogger("prosta")


def _init_logging():
    os.makedirs(LOG_DIR, exist_ok=True)
    logger.setLevel(logging.INFO)
    logger.propagate = False
    if logger.handlers:
        return
    formatter = logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s")
    stream_handler = logging.StreamHandler()
    stream_handler.setFormatter(formatter)
    logger.addHandler(stream_handler)
    global LOG_FILE
    stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    LOG_FILE = os.path.join(LOG_DIR, f"prosta_{stamp}.log")
    suffix = 1
    while os.path.exists(LOG_FILE):
        LOG_FILE = os.path.join(LOG_DIR, f"prosta_{stamp}_{suffix}.log")
        suffix += 1
    file_handler = logging.FileHandler(LOG_FILE, encoding="utf-8")
    file_handler.setFormatter(formatter)
    logger.addHandler(file_handler)

def _init_env():
    global API_KEY, BASE_URL, MODEL
    load_dotenv()
    API_KEY = os.getenv("PROSTA_API_KEY")
    BASE_URL = os.getenv("PROSTA_BASE_URL")
    MODEL = os.getenv("PROSTA_MODEL")

def _init_app():
    global _lock, app
    app = Flask(__name__)
    app.config["TEMPLATES_AUTO_RELOAD"] = True
    app.config["MAX_CONTENT_LENGTH"] = 50 * 1024 * 1024
    _lock = threading.Lock()

def _init_ai(history=None):
    ai.init_client(API_KEY, BASE_URL, history=history)


_init_logging()
_init_env()
_init_app()
_init_ai()
logger.info("app initialized model=%s base_url=%s", MODEL, BASE_URL)
logger.info("log file=%s", LOG_FILE)


@app.get("/")
def index():
    return render_template("index.html")

# 输入
@app.post("/api/chat")
def chat():
    data = request.get_json(silent=True) or {}
    message = str(data.get("message") or "").strip()
    images = data.get("images") or []
    if not message and not images:
        return jsonify({"error": "消息不能为空"}), 400
    if not isinstance(images, list) or not all(isinstance(i, str) for i in images):
        return jsonify({"error": "images 参数格式错误"}), 400

    logger.info("chat request msg_len=%d images=%d", len(message), len(images))
    try:
        with _lock:
            reply = ai.get_response(MODEL, "high", message, images=images)
        logger.info("chat reply len=%d", len(reply or ""))
        return jsonify({"reply": reply})
    except Exception as exc:
        logger.exception("chat request failed")
        return jsonify({"error": f"模型调用失败：{exc}"}), 502

# 输出
@app.post("/api/chat_stream")
def chat_stream():
    data = request.get_json(silent=True) or {}
    message = str(data.get("message") or "").strip()
    images = data.get("images") or []
    conversation_id = data.get("conversation_id")
    if not message and not images:
        return jsonify({"error": "消息不能为空"}), 400
    if not isinstance(images, list) or not all(isinstance(i, str) for i in images):
        return jsonify({"error": "images 参数格式错误"}), 400

    events = queue.Queue()
    logger.info(
        "chat_stream start conversation_id=%s msg_len=%d attachments=%d",
        conversation_id or "-",
        len(message),
        len(images),
    )

    def run():
        try:
            with _lock:
                conv = (
                    conversations.get_conversation(conversation_id)
                    if conversation_id
                    else None
                )
                if conv is None:
                    conv = conversations.create_conversation()
                    logger.info("conversation created id=%s", conv["id"])
                    events.put({
                        "type": "conversation",
                        "conversation_id": conv["id"],
                        "title": conv["title"],
                        "created_at": conv["created_at"],
                        "updated_at": conv["updated_at"],
                    })
                _init_ai(conversations.to_ai_messages(conv))
                pdfs = conversations.describe_pdfs(conv, images)
                context = {"pdfs": pdfs, "images": [], "reads": []}
                turn_images, attachment_text = conversations.attachment_prompt_text(
                    conv, images, pdf_via_tool=True
                )
                prompt = message
                if pdfs:
                    listing = ", ".join(
                        f"{name} ({info['page_count']} pages)"
                        for name, info in pdfs.items()
                    )
                    prompt = (
                        prompt
                        + f"\n\n[Attached PDFs: {listing}. "
                        "Call read_pdf to read them before answering.]"
                    ).strip()
                if attachment_text:
                    prompt = (prompt + "\n\n" + attachment_text).strip()
                reply = ai.get_response_events(
                    MODEL,
                    "high",
                    prompt,
                    images=turn_images,
                    on_event=events.put,
                    context=context,
                )
                conv = conversations.append_turn(
                    conv["id"],
                    message,
                    images,
                    reply,
                    pdf_reads=context["reads"] or None,
                )
            logger.info(
                "chat_stream done conversation_id=%s reply_len=%d",
                conv["id"],
                len(reply or ""),
            )
            events.put({
                "type": "done",
                "reply": reply,
                "conversation_id": conv["id"],
                "title": conv["title"],
                "updated_at": conv["updated_at"],
            })
        except Exception as exc:
            logger.exception("chat_stream failed conversation_id=%s", conversation_id or "-")
            events.put({"type": "error", "error": f"模型调用失败：{exc}"})

    threading.Thread(target=run, daemon=True).start()

    def generate():
        while True:
            event = events.get()
            yield json.dumps(event, ensure_ascii=False) + "\n"
            if event.get("type") in ("done", "error"):
                break

    return app.response_class(generate(), mimetype="application/x-ndjson")

# 获取对话列表
@app.get("/api/conversations")
def list_conversations():
    with _lock:
        items = conversations.list_conversations()
    return jsonify({"conversations": items})

# 创建新对话
@app.post("/api/conversations")
def create_conversation():
    with _lock:
        conv = conversations.create_conversation()
    logger.info("conversation created id=%s", conv["id"])
    return jsonify({
        "conversation": {
            "id": conv["id"],
            "title": conv["title"],
            "created_at": conv["created_at"],
            "updated_at": conv["updated_at"],
            "messages": [],
        }
    })

# 获取对话
@app.get("/api/conversations/<conversation_id>")
def get_conversation(conversation_id):
    with _lock:
        conv = conversations.get_conversation(conversation_id)
    if conv is None:
        return jsonify({"error": "对话不存在"}), 404
    return jsonify({"conversation": conv})

# 删除对话
@app.delete("/api/conversations/<conversation_id>")
def delete_conversation(conversation_id):
    with _lock:
        deleted = conversations.delete_conversation(conversation_id)
    if not deleted:
        return jsonify({"error": "对话不存在"}), 404
    logger.info("conversation deleted id=%s", conversation_id)
    return jsonify({"ok": True})


def _collect_upload_files(files):
    if not files:
        raise ValueError("没有收到文件")
    pending = []
    for file in files:
        name = file.filename or "image.png"
        ext = os.path.splitext(name)[1].lower()
        mime = (file.mimetype or "").lower()
        if (
            ext not in IMAGE_EXTS
            and ext != ".pdf"
            and not mime.startswith("image/")
            and mime != "application/pdf"
        ):
            raise ValueError(f"仅支持图片或 PDF 文件：{name}")
        data = file.read()
        if not data:
            raise ValueError(f"文件为空：{name}")
        pending.append((name, data))
    return pending

# 上传文件
@app.post("/api/conversations/<conversation_id>/uploads")
def upload_files(conversation_id):
    with _lock:
        if conversations.get_conversation(conversation_id) is None:
            return jsonify({"error": "对话不存在"}), 404
        files = request.files.getlist("files") or request.files.getlist("file")
        try:
            pending = _collect_upload_files(files)
        except ValueError as exc:
            return jsonify({"error": str(exc)}), 400

        saved = [
            conversations.save_upload(conversation_id, name, data)
            for name, data in pending
        ]
    logger.info(
        "upload conversation_id=%s files=%s",
        conversation_id,
        ", ".join(item["filename"] for item in saved),
    )
    return jsonify({"files": saved})

def _count_import_results(events):
    imported = 0
    failed = 0
    for event in events:
        if event.get("type") != "tool_result" or event.get("name") != "add_problem":
            continue
        content = event.get("content") or ""
        ok = False
        if content.lstrip().startswith("{"):
            try:
                ok = "id" in json.loads(content)
            except ValueError:
                ok = False
        if ok:
            imported += 1
        else:
            failed += 1
    return imported, failed


# 导入题目
@app.post("/api/import_problems")
def import_problems():
    files = request.files.getlist("files") or request.files.getlist("file")
    try:
        pending = _collect_upload_files(files)
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400

    import_id = conversations.create_import_workspace()
    saved = [
        conversations.save_import_file(import_id, name, data)
        for name, data in pending
    ]
    local_paths = [item["path"] for item in saved]
    file_names = [item["name"] for item in saved]
    logger.info("import start id=%s files=%s", import_id, ", ".join(file_names))
    events = queue.Queue()

    def run():
        collected = []
        reply = ""

        def forward(event):
            collected.append(event)
            events.put(event)

        result = None
        error = None
        try:
            events.put({
                "type": "stage",
                "stage": "saved",
                "message": f"已保存 {len(saved)} 个附件",
            })
            with _lock:
                events.put({
                    "type": "stage",
                    "stage": "parse",
                    "message": "正在解析附件…",
                })
                import_prompt = (
                    "Identify every problem in the attachments and call add_problem once for each "
                    "problem to store it in the problem bank. For each problem choose 1-4 "
                    "knowledge_points (section ids from the system prompt that the problem actually "
                    "tests; first is the primary one), the correct type, and difficulty, and fill "
                    "in prompt, options (for choice questions), answer, and analysis. If the "
                    "attachments contain multiple problems, call add_problem separately for each "
                    "one. Do not explain the problems to the student here; when the import is "
                    "done, briefly report the result in one sentence."
                )
                pdfs = conversations.describe_pdfs(None, local_paths)
                context = {"pdfs": pdfs, "images": [], "reads": []}
                turn_images, attachment_text = conversations.attachment_prompt_text(
                    None, local_paths, pdf_via_tool=True
                )
                logger.info(
                    "import parsed id=%s images=%d text_len=%d pdfs=%d",
                    import_id,
                    len(turn_images),
                    len(attachment_text or ""),
                    len(pdfs),
                )
                events.put({
                    "type": "stage",
                    "stage": "parsed",
                    "message": (
                        f"附件处理完成：{len(turn_images)} 张图片，"
                        f"文本 {len(attachment_text or '')} 字"
                    ),
                })
                prompt = import_prompt
                if pdfs:
                    listing = ", ".join(
                        f"{name} ({info['page_count']} pages)"
                        for name, info in pdfs.items()
                    )
                    prompt += (
                        f"\n\nAttached PDFs: {listing}. "
                        "Call read_pdf to read them before calling add_problem."
                    )
                if attachment_text:
                    prompt = prompt + "\n\n" + attachment_text
                events.put({
                    "type": "stage",
                    "stage": "ai",
                    "message": "AI 正在识别题目并写入题库…",
                })
                _init_ai()
                reply = ai.get_response_events(
                    MODEL,
                    "high",
                    prompt,
                    images=turn_images,
                    on_event=forward,
                    tools=IMPORT_TOOLS,
                    context=context,
                )
            imported, failed = _count_import_results(collected)
            result = {
                "imported": imported,
                "failed": failed,
                "reply": (reply or "")[:1000],
            }
        except Exception as exc:
            logger.exception("import failed id=%s", import_id)
            error = exc
        finally:
            conversations.delete_import_workspace(import_id)
            logger.info("import cleanup id=%s", import_id)

        if error is not None:
            events.put({"type": "error", "error": f"模型调用失败：{error}"})
            return
        logger.info(
            "import done id=%s imported=%d failed=%d reply_len=%d",
            import_id,
            result["imported"],
            result["failed"],
            len(result["reply"]),
        )
        events.put({"type": "done", **result})

    threading.Thread(target=run, daemon=True).start()

    def generate():
        while True:
            event = events.get()
            yield json.dumps(event, ensure_ascii=False) + "\n"
            if event.get("type") in ("done", "error"):
                break

    return app.response_class(generate(), mimetype="application/x-ndjson")


@app.get("/api/conversations/<conversation_id>/files/<path:filename>")
def get_uploaded_file(conversation_id, filename):
    if conversations.get_conversation(conversation_id) is None:
        return jsonify({"error": "对话不存在"}), 404
    return send_from_directory(conversations.uploads_dir(conversation_id), filename)


@app.get("/api/problems")
def get_problems():
    try:
        chapter_id = (request.args.get("chapter_id") or "all").strip() or "all"
        raw_kps = request.args.getlist("knowledge_point") + request.args.getlist(
            "knowledge_points"
        )
        kps = []
        for item in raw_kps:
            for part in str(item).split(","):
                part = part.strip()
                if part and part not in kps:
                    kps.append(part)
        problem_type = (request.args.get("type") or "").strip() or None
        difficulty_raw = (request.args.get("difficulty") or "").strip()
        query = (request.args.get("q") or "").strip()
        include_deleted = request.args.get("include_deleted") in ("1", "true", "yes")
        try:
            limit = max(1, min(int(request.args.get("limit", 50)), 200))
            offset = max(0, int(request.args.get("offset", 0)))
            difficulty = int(difficulty_raw) if difficulty_raw else None
        except ValueError:
            return jsonify({"error": "参数格式错误"}), 400
        if difficulty is not None and difficulty not in range(1, 6):
            return jsonify({"error": "difficulty 需为 1-5"}), 400

        items = bank.query_questions(
            chapter_id=chapter_id,
            knowledge_points=kps or None,
            problem_type=problem_type,
            difficulty=difficulty,
            query=query,
            include_deleted=include_deleted,
        )
        meta = bank.taxonomy_payload()
        total = len(items)
        page = items[offset : offset + limit]
        return jsonify({
            "title": meta.get("title", "题库"),
            "updated_at": meta.get("updated_at"),
            "total": total,
            "all_total": meta.get("total", 0),
            "chapters": meta.get("chapters", []),
            "filters": {
                "chapter_id": chapter_id,
                "knowledge_points": kps,
                "type": problem_type,
                "difficulty": difficulty,
                "q": query,
            },
            "offset": offset,
            "limit": limit,
            "questions": page,
        })
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    except Exception as exc:
        logger.exception("problem query failed")
        return jsonify({"error": f"题库读取失败：{exc}"}), 500


@app.get("/api/problems/<problem_id>")
def get_problem_detail(problem_id):
    question = bank.get_question(problem_id, include_deleted=True)
    if question is None:
        return jsonify({"error": "题目不存在"}), 404
    return jsonify({"question": question})


@app.post("/api/problems")
def add_problem():
    data = request.get_json(silent=True) or {}
    try:
        question = bank.add_question(
            knowledge_points=data.get("knowledge_points"),
            type=data.get("type"),
            difficulty=data.get("difficulty"),
            prompt=data.get("prompt"),
            answer=data.get("answer"),
            options=data.get("options"),
            analysis=data.get("analysis") or "",
            topic=data.get("topic"),
        )
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    logger.info(
        "problem added id=%s knowledge_points=%s",
        question.get("id"),
        question.get("knowledge_points"),
    )
    return jsonify({"question": question}), 201


@app.delete("/api/problems/<problem_id>")
def delete_problem(problem_id):
    try:
        bank.delete_question(problem_id)
    except ValueError:
        return jsonify({"error": "题目不存在"}), 404
    logger.info("problem soft-deleted id=%s", problem_id)
    return jsonify({"ok": True, "id": problem_id})

@app.post("/api/reset_chat")
def reset_chat():
    with _lock:
        _init_ai()
    logger.info("chat history reset")
    return jsonify({"ok": True})


@app.post("/api/reset_state")
def reset_progress():
    with _lock:
        result = reset_state.reset_state()
    logger.info("teaching state reset result=%s", result)
    return jsonify(result)

def _parse_args():
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=5000)
    return parser.parse_args()


if __name__ == "__main__":
    args = _parse_args()
    app.run(host=args.host, port=args.port, debug=False, threaded=True)
