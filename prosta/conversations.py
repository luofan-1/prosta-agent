import base64
import datetime
import json
import mimetypes
import os
import re
import shutil
import urllib.parse
import uuid


BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONVERSATIONS_DIR = os.path.join(BASE_DIR, "state", "conversations")
IMPORTS_DIR = os.path.join(BASE_DIR, "state", "imports")
LEGACY_FILE = os.path.join(BASE_DIR, "state", "conversations.json")
PDF_MAX_PAGES = 50
PDF_MAX_CHARS = 20000
PDF_MAX_RENDER_PAGES = 5
PDF_RENDER_DPI = 120


def _now():
    return datetime.datetime.now().isoformat(timespec="seconds")


def _valid_id(conversation_id):
    return isinstance(conversation_id, str) and bool(
        re.fullmatch(r"[A-Za-z0-9_-]+", conversation_id)
    )


def conversation_dir(conversation_id):
    if not _valid_id(conversation_id):
        raise ValueError("invalid conversation id")
    return os.path.join(CONVERSATIONS_DIR, conversation_id)


def conversation_file(conversation_id):
    return os.path.join(conversation_dir(conversation_id), "conversation.json")


def uploads_dir(conversation_id):
    return os.path.join(conversation_dir(conversation_id), "uploads")


def _write_conversation(conversation):
    path = conversation_file(conversation["id"])
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(conversation, f, ensure_ascii=False, indent=2)
        f.write("\n")


def _migrate_legacy():
    if not os.path.exists(LEGACY_FILE):
        return
    with open(LEGACY_FILE, encoding="utf-8") as f:
        data = json.load(f)
    conversations = data.get("conversations", []) if isinstance(data, dict) else data
    for conversation in conversations:
        if not isinstance(conversation, dict):
            continue
        cid = conversation.get("id")
        if not _valid_id(cid):
            cid = uuid.uuid4().hex[:12]
            conversation["id"] = cid
        path = conversation_file(cid)
        if not os.path.exists(path):
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8") as f:
                json.dump(conversation, f, ensure_ascii=False, indent=2)
                f.write("\n")
    os.remove(LEGACY_FILE)


def _load_all():
    _migrate_legacy()
    if not os.path.isdir(CONVERSATIONS_DIR):
        return []
    conversations = []
    for name in os.listdir(CONVERSATIONS_DIR):
        path = os.path.join(CONVERSATIONS_DIR, name, "conversation.json")
        if os.path.isfile(path):
            with open(path, encoding="utf-8") as f:
                conversations.append(json.load(f))
    return conversations


def list_conversations():
    conversations = sorted(
        _load_all(), key=lambda c: c.get("updated_at", ""), reverse=True
    )
    return [
        {
            "id": c["id"],
            "title": c.get("title") or "新对话",
            "created_at": c.get("created_at"),
            "updated_at": c.get("updated_at"),
        }
        for c in conversations
    ]


def create_conversation(title="新对话"):
    now = _now()
    conversation = {
        "id": uuid.uuid4().hex[:12],
        "title": title,
        "created_at": now,
        "updated_at": now,
        "messages": [],
    }
    _write_conversation(conversation)
    return conversation


def get_conversation(conversation_id):
    if not _valid_id(conversation_id):
        return None
    _migrate_legacy()
    path = conversation_file(conversation_id)
    if not os.path.isfile(path):
        return None
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def delete_conversation(conversation_id):
    if not _valid_id(conversation_id):
        return False
    _migrate_legacy()
    directory = conversation_dir(conversation_id)
    if not os.path.isdir(directory):
        return False
    shutil.rmtree(directory)
    return True


def append_turn(
    conversation_id, user_text, user_images, assistant_text, pdf_pages=None, pdf_reads=None
):
    conversation = get_conversation(conversation_id) if conversation_id else None
    if conversation is None:
        now = _now()
        conversation = {
            "id": conversation_id if _valid_id(conversation_id) else uuid.uuid4().hex[:12],
            "title": "新对话",
            "created_at": now,
            "updated_at": now,
            "messages": [],
        }

    now = _now()
    user_message = {
        "role": "user",
        "content": user_text,
        "images": user_images or [],
        "time": now,
    }
    if pdf_pages:
        user_message["pdf_pages"] = pdf_pages
    if pdf_reads:
        user_message["pdf_reads"] = pdf_reads
    conversation.setdefault("messages", []).append(user_message)
    conversation["messages"].append({
        "role": "assistant",
        "content": assistant_text or "",
        "time": _now(),
    })
    if conversation.get("title") in ("", "新对话", None):
        if user_text.strip():
            conversation["title"] = user_text.strip().replace("\n", " ")[:24]
        elif user_images:
            conversation["title"] = "文件对话"
    conversation["updated_at"] = now
    _write_conversation(conversation)
    return conversation


def _save_unique(directory, original_name, data):
    name = os.path.basename(original_name or "image.png")
    name = re.sub(r'[\\/:*?"<>|]', "_", name).strip() or "image.png"
    base, ext = os.path.splitext(name)
    if not ext:
        ext = ".png"
    os.makedirs(directory, exist_ok=True)
    candidate = f"{base}{ext}"
    index = 1
    while os.path.exists(os.path.join(directory, candidate)):
        candidate = f"{base}_{index}{ext}"
        index += 1
    with open(os.path.join(directory, candidate), "wb") as f:
        f.write(data)
    return name, candidate


def save_upload(conversation_id, original_name, data):
    if get_conversation(conversation_id) is None:
        raise FileNotFoundError("conversation not found")
    directory = uploads_dir(conversation_id)
    name, candidate = _save_unique(directory, original_name, data)
    encoded = urllib.parse.quote(candidate)
    return {
        "name": name,
        "filename": candidate,
        "url": f"/api/conversations/{conversation_id}/files/{encoded}",
    }


def create_import_workspace():
    import_id = uuid.uuid4().hex[:12]
    os.makedirs(os.path.join(IMPORTS_DIR, import_id, "uploads"), exist_ok=True)
    return import_id


def save_import_file(import_id, original_name, data):
    directory = os.path.join(IMPORTS_DIR, import_id, "uploads")
    name, filename = _save_unique(directory, original_name, data)
    return {
        "name": name,
        "filename": filename,
        "path": os.path.join(directory, filename),
    }


def delete_import_workspace(import_id):
    if not _valid_id(import_id):
        return
    shutil.rmtree(os.path.join(IMPORTS_DIR, import_id), ignore_errors=True)


def resolve_image_path(conversation, image):
    """Map an uploaded conversation image URL to its local file path."""
    if not isinstance(image, str):
        return image
    if image.startswith(("data:", "http://", "https://")):
        return image
    if os.path.isfile(image):
        return image
    if not conversation:
        return image
    prefix = f"/api/conversations/{conversation['id']}/files/"
    if image.startswith(prefix):
        filename = urllib.parse.unquote(os.path.basename(image))
        path = os.path.join(uploads_dir(conversation["id"]), filename)
        if os.path.isfile(path):
            return path
    return image


def _resolve_image(conversation, image):
    path_or_url = resolve_image_path(conversation, image)
    if not isinstance(path_or_url, str):
        return path_or_url
    if path_or_url.startswith(("data:", "http://", "https://")):
        return path_or_url
    if os.path.isfile(path_or_url):
        mime = mimetypes.guess_type(path_or_url)[0] or "image/png"
        with open(path_or_url, "rb") as f:
            encoded = base64.b64encode(f.read()).decode("ascii")
        return f"data:{mime};base64,{encoded}"
    return path_or_url


def _read_pdf_text(path):
    try:
        from pypdf import PdfReader
    except ImportError:
        return "", "服务端未安装 pypdf"
    try:
        reader = PdfReader(path)
    except Exception as exc:
        return "", f"PDF 解析失败：{exc}"
    parts = []
    for page in reader.pages[:PDF_MAX_PAGES]:
        try:
            parts.append(page.extract_text() or "")
        except Exception:
            continue
    return "\n".join(parts).strip(), None


def _render_pdf_pages(pdf_path, pages=None, dpi=PDF_RENDER_DPI):
    try:
        import pymupdf
    except ImportError:
        return []
    try:
        doc = pymupdf.open(pdf_path)
    except Exception:
        return []
    out_dir = os.path.join(os.path.dirname(pdf_path), "_rendered")
    os.makedirs(out_dir, exist_ok=True)
    stem = os.path.splitext(os.path.basename(pdf_path))[0]
    if pages is None:
        pages = range(1, min(len(doc), PDF_MAX_RENDER_PAGES) + 1)
    rendered = []
    try:
        for page_no in pages:
            index = page_no - 1
            if index < 0 or index >= len(doc):
                continue
            out_path = os.path.join(out_dir, f"{stem}_p{page_no}.png")
            if not os.path.isfile(out_path):
                page = doc.load_page(index)
                pix = page.get_pixmap(dpi=dpi)
                pix.save(out_path)
            rendered.append((page_no, out_path))
    finally:
        doc.close()
    return rendered


def _pdf_page_count(path):
    try:
        import pymupdf

        doc = pymupdf.open(path)
        count = len(doc)
        doc.close()
        return count
    except Exception:
        pass
    try:
        from pypdf import PdfReader

        return len(PdfReader(path).pages)
    except Exception:
        return 0


def describe_pdfs(conversation, attachments):
    """Return a whitelist mapping PDF filename to local path and page count."""
    pdfs = {}
    for attachment in attachments or []:
        local = resolve_image_path(conversation, attachment)
        if (
            isinstance(local, str)
            and local.lower().endswith(".pdf")
            and os.path.isfile(local)
        ):
            name = os.path.basename(local)
            pdfs[name] = {"path": local, "page_count": _pdf_page_count(local)}
    return pdfs


def normalize_pdf_pages(pages, page_count, default_pages=PDF_MAX_RENDER_PAGES):
    if pages is None:
        return list(range(1, min(page_count or default_pages, default_pages) + 1))
    if isinstance(pages, str):
        raw = []
        for chunk in pages.split(","):
            chunk = chunk.strip()
            if not chunk:
                continue
            if "-" in chunk:
                start, _, end = chunk.partition("-")
                try:
                    start, end = int(start), int(end)
                except ValueError:
                    continue
                if start > end:
                    start, end = end, start
                raw.extend(range(start, end + 1))
            else:
                try:
                    raw.append(int(chunk))
                except ValueError:
                    continue
    elif isinstance(pages, int) and not isinstance(pages, bool):
        raw = [pages]
    elif isinstance(pages, (list, tuple)):
        raw = [p for p in pages if isinstance(p, int) and not isinstance(p, bool)]
    else:
        raw = []
    selected = []
    for page in raw:
        if page < 1 or (page_count and page > page_count):
            continue
        if page not in selected:
            selected.append(page)
    return selected


def pdf_page_text(path, pages):
    try:
        from pypdf import PdfReader
    except ImportError:
        raise RuntimeError("服务端未安装 pypdf")
    try:
        reader = PdfReader(path)
    except Exception as exc:
        raise RuntimeError(f"PDF 解析失败：{exc}")
    parts = []
    empty = []
    for page_no in pages:
        index = page_no - 1
        if index < 0 or index >= len(reader.pages):
            continue
        try:
            text = (reader.pages[index].extract_text() or "").strip()
        except Exception:
            text = ""
        if not text:
            empty.append(page_no)
            continue
        parts.append((page_no, text))
    return parts, empty


def attachment_prompt_text(
    conversation, attachments, pdf_pages=None, pdf_reads=None, pdf_via_tool=False
):
    """Split attachments into image paths and extra text (PDF text or rendered pages)."""
    images = []
    parts = []
    for attachment in attachments or []:
        local = resolve_image_path(conversation, attachment)
        if (
            isinstance(local, str)
            and local.lower().endswith(".pdf")
            and os.path.isfile(local)
        ):
            if pdf_via_tool:
                continue
            name = os.path.basename(local)
            if pdf_reads is not None:
                page_count = _pdf_page_count(local)
                reads = [r for r in pdf_reads if r.get("name") == name]
                for read in reads:
                    pages = normalize_pdf_pages(read.get("pages"), page_count)
                    if read.get("render"):
                        rendered = _render_pdf_pages(local, pages=pages)
                        if rendered:
                            images.extend(path for _, path in rendered)
                            nums = ", ".join(str(no) for no, _ in rendered)
                            parts.append(
                                f"[PDF 附件：{name}（已将第 {nums} 页转为图片）]"
                            )
                    else:
                        page_parts, empty = pdf_page_text(local, pages)
                        if page_parts:
                            body = "\n".join(
                                f"[第 {no} 页]\n{text}" for no, text in page_parts
                            )
                            if len(body) > PDF_MAX_CHARS:
                                body = body[:PDF_MAX_CHARS] + "\n...[PDF 内容过长，已截断]"
                            parts.append(f"[PDF 附件：{name}]\n{body}")
                        if empty:
                            nums = ", ".join(str(no) for no in empty)
                            parts.append(
                                f"[PDF 附件：{name} 第 {nums} 页没有可提取的文字]"
                            )
                continue
            text, error = _read_pdf_text(local)
            if text:
                if len(text) > PDF_MAX_CHARS:
                    text = text[:PDF_MAX_CHARS] + "\n...[PDF 内容过长，已截断]"
                parts.append(f"[PDF 附件：{name}]\n{text}")
                continue
            pages = (pdf_pages or {}).get(name)
            rendered = _render_pdf_pages(local, pages=pages)
            if not rendered and pages:
                rendered = _render_pdf_pages(local)
            if rendered:
                images.extend(path for _, path in rendered)
                nums = ", ".join(str(page_no) for page_no, _ in rendered)
                parts.append(
                    f"[PDF 附件：{name}（扫描版/无文字层，已将第 {nums} 页转为图片，请直接看图回答）]"
                )
            else:
                reason = error or "PDF 中没有可提取的文字，且页面渲染失败"
                parts.append(f"[PDF 附件：{name}]\n（{reason}）")
        else:
            images.append(local)
    return images, "\n\n".join(parts)


def to_ai_messages(conversation):
    messages = []
    for message in conversation.get("messages", []):
        role = message.get("role")
        if role == "user":
            text = message.get("content") or ""
            attachments = message.get("images") or []
            images, extra_text = attachment_prompt_text(
                conversation,
                attachments,
                pdf_pages=message.get("pdf_pages"),
                pdf_reads=message.get("pdf_reads"),
            )
            if extra_text:
                text = (text + "\n\n" + extra_text).strip()
            if images:
                content = [{"type": "text", "text": text or "请识别图片内容。"}]
                for image in images:
                    content.append({
                        "type": "image_url",
                        "image_url": {"url": _resolve_image(conversation, image)},
                    })
                messages.append({"role": "user", "content": content})
            else:
                messages.append({"role": "user", "content": text})
        elif role == "assistant":
            messages.append({
                "role": "assistant",
                "content": message.get("content") or "",
            })
    return messages
