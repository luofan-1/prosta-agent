import base64
import json
import logging
import mimetypes

from openai import OpenAI

from .prompt import system_prompt
from .tools import call_tool, tool_list

maxn_iter = 50
logger = logging.getLogger("prosta.ai")


def _brief(value, limit=400):
    text = str(value)
    return text if len(text) <= limit else text[:limit] + "..."

def _image_data_url(image):
    if image.startswith(("http://", "https://", "data:")):
        return image
    mime = mimetypes.guess_type(image)[0] or "image/png"
    with open(image, "rb") as f:
        data = base64.b64encode(f.read()).decode("ascii")
    return f"data:{mime};base64,{data}"


def init_client(api_key, base_url, history=None):
    global client, messages
    messages = []
    messages.append({
        "role": "system",
        "content": system_prompt,
    })
    if history:
        messages.extend(history)
    client = OpenAI(api_key=api_key, base_url=base_url)


def _stream_completion(model, reasoning_effort, emit, tools=None):
    effective_tools = tool_list if tools is None else tools
    kwargs = {
        "model": model,
        "messages": messages,
        "stream": True,
        "reasoning_effort": reasoning_effort,
        "extra_body": {"thinking": {"type": "enabled"}},
    }
    if effective_tools:
        kwargs["tools"] = effective_tools
    stream = client.chat.completions.create(**kwargs)

    content_parts = []
    reasoning_parts = []
    tool_parts = {}
    tool_order = []

    for chunk in stream:
        choices = getattr(chunk, "choices", None) or []
        if not choices:
            continue
        delta = choices[0].delta

        reasoning = getattr(delta, "reasoning_content", None)
        if reasoning:
            reasoning_parts.append(reasoning)
            emit({"type": "reasoning_delta", "content": reasoning})

        content = getattr(delta, "content", None)
        if content:
            content_parts.append(content)
            emit({"type": "answer_delta", "content": content})

        for tc in getattr(delta, "tool_calls", None) or []:
            idx = getattr(tc, "index", None)
            if idx is None:
                idx = len(tool_order)
            if idx not in tool_parts:
                tool_parts[idx] = {
                    "id": "",
                    "type": "function",
                    "function": {"name": "", "arguments": ""},
                }
                tool_order.append(idx)
            part = tool_parts[idx]
            if getattr(tc, "id", None):
                part["id"] = tc.id
            if getattr(tc, "function", None):
                if tc.function.name:
                    part["function"]["name"] += tc.function.name
                if tc.function.arguments:
                    part["function"]["arguments"] += tc.function.arguments

    return {
        "content": "".join(content_parts),
        "reasoning_content": "".join(reasoning_parts),
        "tool_calls": [tool_parts[i] for i in tool_order],
    }


def _run(
    model, reasoning_effort, msg, images=None, on_event=None, tools=None, context=None
):
    def emit(event):
        if on_event:
            on_event(event)

    effective_tools = tool_list if tools is None else tools
    allowed_tools = {t["function"]["name"] for t in effective_tools}

    if images:
        content = [{"type": "text", "text": msg or "请识别图片内容。"}]
        for image in images:
            content.append({
                "type": "image_url",
                "image_url": {"url": _image_data_url(image)},
            })
    else:
        content = msg
    messages.append({
        "role": "user",
        "content": content,
    })
    logger.info(
        "chat request model=%s history=%d images=%d msg_len=%d",
        model,
        len(messages),
        len(images or []),
        len(msg or ""),
    )

    for _ in range(maxn_iter):
        message = _stream_completion(
            model, reasoning_effort, emit, tools=effective_tools
        )
        reasoning = message["reasoning_content"]
        tool_calls = message["tool_calls"]

        if not tool_calls:
            ret = message["content"]
            messages.append({
                "role": "assistant",
                "content": ret,
            })
            logger.info("chat reply model=%s len=%d", model, len(ret or ""))
            return ret

        assistant_msg = {
            "role": "assistant",
            "content": message["content"],
            "tool_calls": tool_calls,
        }
        if reasoning:
            assistant_msg["reasoning_content"] = reasoning
        messages.append(assistant_msg)

        # toolcalls
        for tc in tool_calls:
            name = tc["function"]["name"]
            try:
                args = json.loads(tc["function"]["arguments"] or "{}")
            except json.JSONDecodeError:
                args = {}
            emit({
                "type": "tool_call",
                "id": tc["id"],
                "name": name,
                "arguments": args,
            })
            logger.info("tool call name=%s args=%s", name, _brief(args))
            if name not in allowed_tools:
                result = (
                    f"Tool '{name}' is disabled for this request; "
                    f"available tools: {', '.join(sorted(allowed_tools)) or 'none'}."
                )
                logger.warning("blocked tool call name=%s", name)
            else:
                result = call_tool(name, args, context=context)
            logger.info("tool result name=%s result=%s", name, _brief(result))
            emit({
                "type": "tool_result",
                "id": tc["id"],
                "name": name,
                "content": result,
            })
            messages.append({
                "role": "tool",
                "tool_call_id": tc["id"],
                "content": result,
            })

        pending_images = (context or {}).get("images") or []
        if pending_images:
            labels = ", ".join(item.get("label", "") for item in pending_images)
            content = [{
                "type": "text",
                "text": f"[Rendered PDF pages: {labels}]",
            }]
            for item in pending_images:
                content.append({
                    "type": "image_url",
                    "image_url": {"url": _image_data_url(item["path"])},
                })
            messages.append({"role": "user", "content": content})
            logger.info(
                "injected rendered page images count=%d labels=%s",
                len(pending_images),
                labels,
            )
            context["images"] = []

    logger.warning("max tool iterations reached (%d)", maxn_iter)
    return "Exceeded max iterations."


def get_response(model, reasoning_effort, msg, images=None, tools=None, context=None):
    return _run(
        model, reasoning_effort, msg, images, tools=tools, context=context
    )


def get_response_events(
    model,
    reasoning_effort,
    msg,
    images=None,
    on_event=None,
    tools=None,
    context=None,
):
    return _run(
        model,
        reasoning_effort,
        msg,
        images,
        on_event=on_event,
        tools=tools,
        context=context,
    )
