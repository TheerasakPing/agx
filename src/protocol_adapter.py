from __future__ import annotations

"""Pure, side-effect-free OpenAI/Anthropic request normalization for AGX.

This first compatibility slice deliberately rejects executable tool calls. Tool
execution is not enabled until it can be routed through AGX's Action Card gate.
"""

from typing import Any


class ProtocolRequestError(ValueError):
    def __init__(self, protocol: str, status_code: int, message: str) -> None:
        super().__init__(message)
        self.protocol = protocol
        self.status_code = int(status_code)
        self.message = message


def _fail(protocol: str, message: str, status_code: int = 400) -> None:
    raise ProtocolRequestError(protocol, status_code, message)


def _text_content(value: Any, protocol: str) -> str:
    if isinstance(value, str):
        return value
    if value is None:
        return ""
    if not isinstance(value, list):
        _fail(protocol, "Message content must be text or an array of text blocks.")
    parts: list[str] = []
    for block in value:
        if isinstance(block, str):
            parts.append(block)
        elif isinstance(block, dict):
            kind = str(block.get("type") or "text").lower()
            if kind in ("text", "input_text", "output_text"):
                text = block.get("text")
                if isinstance(text, str):
                    parts.append(text)
            elif kind in ("image", "image_url", "input_image", "document"):
                _fail(protocol, "Image/document input is not supported by AGX's text gateway.")
            elif kind in ("tool_use", "tool_result", "function_call", "function_call_output"):
                _fail(protocol, "Tool calls are disabled until Action Card approval routing is available.")
            elif kind in ("thinking", "redacted_thinking", "reasoning"):
                continue
            else:
                _fail(protocol, f"Unsupported content block type: {kind}.")
        else:
            _fail(protocol, "Content blocks must be strings or objects.")
    return "\n".join(parts)


def _compose_prompt(protocol: str, system_parts: list[str], turns: list[tuple[str, str]]) -> str:
    if not turns and not any(part.strip() for part in system_parts):
        _fail(protocol, "Request contains no usable text.")
    system_text = "\n\n".join(part.strip() for part in system_parts if part.strip())
    if len(turns) == 1 and turns[0][0] == "User" and not system_text:
        return turns[0][1]
    blocks: list[str] = []
    if system_text:
        blocks.append(f"[System Instruction]\n{system_text}")
    if len(turns) == 1 and turns[0][0] == "User":
        blocks.append(turns[0][1])
    else:
        blocks.extend(f"[{role}]\n{text}" for role, text in turns)
    return "\n\n".join(blocks)


def _effort(value: Any, fallback: str = "") -> str:
    raw = str(value or "").strip().lower()
    aliases = {"none": "low", "minimal": "low", "xhigh": "max", "extended": "high"}
    return aliases.get(raw, raw) or fallback or "auto"


def compile_openai_chat_request(
    body: dict[str, Any], *, default_effort: str = "", header_effort: str = "", model_inferred_effort: str = ""
) -> dict[str, Any]:
    """Compile OpenAI Chat Completions JSON into an AGX text execution plan."""
    if not isinstance(body, dict):
        _fail("openai", "Request body must be a JSON object.")
    if body.get("tools") or body.get("functions") or body.get("tool_choice") not in (None, "none"):
        _fail("openai", "Client tools are disabled until Action Card approval routing is available.")
    messages = body.get("messages")
    if not isinstance(messages, list) or not messages:
        _fail("openai", "Field 'messages' is required and must be a non-empty array.")
    system: list[str] = []
    turns: list[tuple[str, str]] = []
    for msg in messages:
        if not isinstance(msg, dict):
            continue
        role = str(msg.get("role") or "user").strip().lower()
        if msg.get("tool_calls") or msg.get("function_call"):
            _fail("openai", "Tool calls are disabled until Action Card approval routing is available.")
        text = _text_content(msg.get("content"), "openai")
        if role in ("system", "developer"):
            if text.strip():
                system.append(text.strip())
        elif role in ("user", "assistant"):
            if text:
                turns.append(("User" if role == "user" else "Model", text))
        elif role in ("tool", "function"):
            if text:
                turns.append(("Tool", f"[Tool Result name={msg.get('name', '')}]\n{text}"))
        else:
            _fail("openai", f"Unsupported message role: {role}.")
    response_format = body.get("response_format")
    if isinstance(response_format, dict):
        fmt = str(response_format.get("type") or "").lower()
        if fmt == "json_object":
            system.append("Respond strictly with valid raw JSON (no markdown code fences or prose).")
        elif fmt == "json_schema":
            schema = response_format.get("json_schema")
            if isinstance(schema, dict) and schema.get("schema") is not None:
                import json
                system.append("Respond strictly with valid raw JSON matching this schema: " + json.dumps(schema["schema"], ensure_ascii=False, separators=(",", ":")))
    effort_value = header_effort or body.get("reasoning_effort") or model_inferred_effort or default_effort
    stop = body.get("stop")
    stops = [stop] if isinstance(stop, str) and stop else ([x for x in stop if isinstance(x, str) and x] if isinstance(stop, list) else [])
    stream_options = body.get("stream_options")
    return {
        "protocol": "openai", "prompt": _compose_prompt("openai", system, turns),
        "effort": _effort(effort_value), "include_thoughts": body.get("include_reasoning") is not False and body.get("enable_thinking") is not False,
        "stop_sequences": stops, "stream": bool(body.get("stream")),
        "include_usage": bool(isinstance(stream_options, dict) and stream_options.get("include_usage")),
        "tools": [], "allowed_tool_names": set(), "tool_nonce": "",
    }


def compile_openai_responses_request(
    body: dict[str, Any], *, default_effort: str = "", header_effort: str = "", model_inferred_effort: str = ""
) -> dict[str, Any]:
    """Compile OpenAI Responses API input into the Chat Completions adapter."""
    if not isinstance(body, dict):
        _fail("openai", "Request body must be a JSON object.")
    raw_input = body.get("input")
    messages: list[dict[str, Any]] = []
    instructions = body.get("instructions")
    if isinstance(instructions, str) and instructions.strip():
        messages.append({"role": "system", "content": instructions})
    if isinstance(raw_input, str):
        messages.append({"role": "user", "content": raw_input})
    elif isinstance(raw_input, list):
        for item in raw_input:
            if isinstance(item, str):
                messages.append({"role": "user", "content": item})
            elif isinstance(item, dict):
                kind = str(item.get("type") or "").lower()
                if kind in ("function_call", "function_call_output"):
                    _fail("openai", "Responses API tool calls are disabled until Action Card approval routing is available.")
                if kind == "reasoning":
                    continue
                role = str(item.get("role") or ("assistant" if kind == "message" and item.get("role") == "assistant" else "user"))
                messages.append({"role": role, "content": item.get("content", "")})
    else:
        _fail("openai", "Field 'input' is required in /v1/responses request.")
    reasoning = body.get("reasoning")
    effort = reasoning.get("effort") if isinstance(reasoning, dict) else body.get("reasoning_effort")
    chat = {
        "messages": messages, "stream": body.get("stream"), "reasoning_effort": effort,
        "tools": body.get("tools"), "tool_choice": body.get("tool_choice"),
    }
    text_cfg = body.get("text")
    if isinstance(text_cfg, dict) and isinstance(text_cfg.get("format"), dict):
        fmt = text_cfg["format"]
        if fmt.get("type") == "json_object":
            chat["response_format"] = {"type": "json_object"}
        elif fmt.get("type") == "json_schema":
            chat["response_format"] = {"type": "json_schema", "json_schema": fmt}
    return compile_openai_chat_request(chat, default_effort=default_effort, header_effort=header_effort, model_inferred_effort=model_inferred_effort)


def compile_anthropic_messages_request(
    body: dict[str, Any], *, default_effort: str = "", header_effort: str = "", model_inferred_effort: str = ""
) -> dict[str, Any]:
    """Compile Anthropic Messages JSON into an AGX text execution plan."""
    if not isinstance(body, dict):
        _fail("anthropic", "Request body must be a JSON object.")
    if body.get("tools") or body.get("tool_choice") not in (None, "none"):
        _fail("anthropic", "Client tools are disabled until Action Card approval routing is available.")
    messages = body.get("messages")
    if not isinstance(messages, list) or not messages:
        _fail("anthropic", "Field 'messages' is required and must be a non-empty array.")
    system: list[str] = []
    raw_system = body.get("system")
    if raw_system:
        system_text = _text_content(raw_system, "anthropic")
        if system_text.strip():
            system.append(system_text.strip())
    turns: list[tuple[str, str]] = []
    for msg in messages:
        if not isinstance(msg, dict):
            continue
        role = str(msg.get("role") or "user").strip().lower()
        if role not in ("user", "assistant"):
            _fail("anthropic", f"Unsupported message role: {role}.")
        text = _text_content(msg.get("content"), "anthropic")
        if text:
            turns.append(("User" if role == "user" else "Model", text))
    thinking = body.get("thinking")
    thinking_type = str(thinking.get("type") or "").lower() if isinstance(thinking, dict) else ""
    effort_value = header_effort
    if not effort_value and isinstance(thinking, dict) and isinstance(thinking.get("budget_tokens"), (int, float)):
        budget = int(thinking["budget_tokens"])
        effort_value = "low" if budget <= 2048 else ("medium" if budget <= 8192 else ("high" if budget <= 24576 else "max"))
    output_config = body.get("output_config")
    if not effort_value and isinstance(output_config, dict):
        effort_value = output_config.get("effort", "")
    effort_value = effort_value or model_inferred_effort or default_effort
    stops = body.get("stop_sequences")
    return {
        "protocol": "anthropic", "prompt": _compose_prompt("anthropic", system, turns),
        "effort": _effort(effort_value), "include_thoughts": thinking_type in ("enabled", "adaptive"),
        "stop_sequences": [x for x in stops if isinstance(x, str) and x] if isinstance(stops, list) else [],
        "stream": bool(body.get("stream")), "tools": [], "allowed_tool_names": set(), "tool_nonce": "",
    }
