from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any, Iterator

from .scanner import SourceFile

ACTOR_USER_PROMPT = "user_prompt"
ACTOR_TOOL_RESULT = "tool_result"
ACTOR_ASSISTANT = "assistant"
ACTOR_META = "meta"
ACTOR_OTHER = "other"


def fmt_dt(dt: datetime) -> str:
    return f"{dt:%Y-%m-%d %H:%M:%S}.{dt.microsecond // 1000:03d}"


def parse_ts(value: Any) -> tuple[str, str]:
    if isinstance(value, bool):
        return "", ""
    if isinstance(value, (int, float)):
        try:
            return fmt_dt(datetime.fromtimestamp(value / 1000, timezone.utc)), str(
                int(value)
            )
        except (OverflowError, OSError, ValueError):
            return str(value), ""
    if not isinstance(value, str) or not value:
        return "", ""
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return value, ""
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    dt = dt.astimezone(timezone.utc)
    return fmt_dt(dt), str(int(dt.timestamp() * 1000))


_DECODER = json.JSONDecoder(strict=False)

MAX_CELL = 32000


def iter_records(src: SourceFile) -> Iterator[tuple[int, dict]]:
    src.record_count = 0
    src.parse_errors = 0
    text = src.path.read_text(encoding="utf-8-sig", errors="replace")
    idx, size = 0, len(text)
    in_bad_region = False
    counted_to, line_no = 0, 1

    while idx < size:
        while idx < size and text[idx].isspace():
            idx += 1
        if idx >= size:
            break

        line_no += text.count("\n", counted_to, idx)
        counted_to = idx
        try:
            obj, end = _DECODER.raw_decode(text, idx)
        except json.JSONDecodeError:
            if not in_bad_region:
                src.parse_errors += 1
                in_bad_region = True
            nl = text.find("\n", idx)
            idx = size if nl == -1 else nl + 1
            continue

        in_bad_region = False
        idx = end
        if isinstance(obj, dict):
            src.record_count += 1
            yield line_no, obj
        else:
            src.parse_errors += 1


def _clip(text: str) -> str:
    if len(text) <= MAX_CELL:
        return text
    return text[:MAX_CELL] + f"…[truncated, {len(text)} chars total]"


def _preview(text: str, limit: int) -> str:
    if limit <= 0:
        return ""
    flat = " ".join(text.split())
    return flat if len(flat) <= limit else flat[: limit - 1] + "…"


def classify(obj: dict) -> str:
    rtype = obj.get("type")
    if rtype == "assistant":
        return ACTOR_ASSISTANT
    if rtype != "user":
        return ACTOR_OTHER
    if obj.get("isMeta"):
        return ACTOR_META
    content = (obj.get("message") or {}).get("content")
    if isinstance(content, str):
        return ACTOR_USER_PROMPT
    if isinstance(content, list):
        if any(
            isinstance(b, dict) and b.get("type") == "tool_result" for b in content
        ):
            return ACTOR_TOOL_RESULT
        return ACTOR_USER_PROMPT
    return ACTOR_OTHER


def _content_blocks(message: Any) -> list[dict]:
    if not isinstance(message, dict):
        return []
    content = message.get("content")
    if isinstance(content, str):
        return [{"type": "text", "text": content}]
    if isinstance(content, list):
        return [b for b in content if isinstance(b, dict)]
    return []


def _result_text(content: Any) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = []
        for b in content:
            if isinstance(b, dict):
                parts.append(b.get("text") or b.get("type") or "")
            else:
                parts.append(str(b))
        return "\n".join(parts)
    if content is None:
        return ""
    return json.dumps(content, ensure_ascii=False)


MESSAGE_COLUMNS = [
    "timestamp_utc", "actor", "model", "stop_reason",
    "total_tokens", "input_tokens", "output_tokens",
    "cache_creation_input_tokens", "cache_read_input_tokens",
    "n_tool_use", "tool_names", "n_thinking", "thinking_redacted", "text_chars",
    "is_sidechain", "agent_name", "session_id", "cwd", "git_branch", "version",
    "record_type", "entrypoint", "session_kind", "user_type", "service_tier",
    "is_meta", "is_api_error", "subtype",
    "n_blocks", "block_types", "thinking_chars",
    "is_root", "uuid", "parent_uuid", "message_id", "request_id", "prompt_id",
    "agent_id", "alt_session_id", "project_dir",
    "source_file", "line_no", "epoch_ms",
    "text_preview",
]

TOOL_COLUMNS = [
    "assistant_timestamp_utc", "tool_name", "latency_ms", "is_error",
    "input_chars", "result_chars", "caller_type",
    "model", "is_sidechain", "session_id",
    "assistant_uuid", "tool_use_id", "result_uuid", "result_timestamp_utc",
    "agent_id", "source_file",
    "input_json", "result_preview",
]


def message_row(
    obj: dict, src: SourceFile, line_no: int, preview_chars: int
) -> dict[str, Any]:
    message = obj.get("message") if isinstance(obj.get("message"), dict) else {}
    usage = message.get("usage") if isinstance(message.get("usage"), dict) else {}
    blocks = _content_blocks(message)

    ts_utc, epoch = parse_ts(obj.get("timestamp"))

    tool_names = [b.get("name", "") for b in blocks if b.get("type") == "tool_use"]

    thinking_blocks = [b for b in blocks if b.get("type") == "thinking"]
    thinking = "".join(b.get("thinking") or "" for b in thinking_blocks)
    redacted = sum(
        1 for b in thinking_blocks if not b.get("thinking") and b.get("signature")
    )
    texts = []
    for b in blocks:
        if b.get("type") == "text":
            texts.append(b.get("text", ""))
        elif b.get("type") == "tool_result":
            texts.append(_result_text(b.get("content")))
    text = "\n".join(t for t in texts if t)

    def _int(key: str) -> int:
        val = usage.get(key)
        return val if isinstance(val, int) else 0

    inp, out = _int("input_tokens"), _int("output_tokens")
    cc, cr = _int("cache_creation_input_tokens"), _int("cache_read_input_tokens")

    def _tok(value: int) -> Any:
        return value if usage else ""

    return {
        "source_file": src.relpath,
        "line_no": line_no,
        "record_type": obj.get("type", ""),
        "actor": classify(obj),
        "session_id": obj.get("sessionId") or src.session_id,
        "alt_session_id": obj.get("session_id", ""),
        "project_dir": src.project_dir,
        "uuid": obj.get("uuid", ""),
        "parent_uuid": obj.get("parentUuid") or "",
        "is_root": obj.get("parentUuid", "__absent__") is None,
        "timestamp_utc": ts_utc,
        "epoch_ms": epoch,
        "is_sidechain": bool(obj.get("isSidechain")),
        "agent_id": obj.get("agentId") or src.agent_id,
        "agent_name": obj.get("agentName", ""),
        "request_id": obj.get("requestId", ""),
        "prompt_id": obj.get("promptId", ""),
        "message_id": message.get("id", ""),
        "model": message.get("model", ""),
        "stop_reason": message.get("stop_reason") or "",
        "service_tier": usage.get("service_tier", ""),
        "input_tokens": _tok(inp),
        "output_tokens": _tok(out),
        "cache_creation_input_tokens": _tok(cc),
        "cache_read_input_tokens": _tok(cr),
        "total_tokens": _tok(inp + out + cc + cr),
        "n_blocks": len(blocks),
        "block_types": "|".join(sorted({b.get("type", "?") for b in blocks})),
        "n_tool_use": len(tool_names),
        "tool_names": "|".join(tool_names),
        "n_thinking": len(thinking_blocks),
        "thinking_chars": len(thinking),
        "thinking_redacted": redacted,
        "text_chars": len(text),
        "text_preview": _preview(text, preview_chars),
        "cwd": obj.get("cwd", ""),
        "git_branch": obj.get("gitBranch", ""),
        "version": obj.get("version", ""),
        "user_type": obj.get("userType", ""),
        "entrypoint": obj.get("entrypoint", ""),
        "session_kind": obj.get("sessionKind", ""),
        "is_meta": bool(obj.get("isMeta")),
        "is_api_error": bool(obj.get("isApiErrorMessage")),
        "subtype": obj.get("subtype", ""),
    }


def tool_use_rows(
    obj: dict, src: SourceFile, row: dict, preview_chars: int
) -> list[dict[str, Any]]:
    message = obj.get("message") if isinstance(obj.get("message"), dict) else {}
    out = []
    for b in _content_blocks(message):
        if b.get("type") != "tool_use":
            continue
        raw = json.dumps(b.get("input", {}), ensure_ascii=False, sort_keys=True)
        caller = b.get("caller")
        out.append(
            {
                "source_file": src.relpath,
                "session_id": row["session_id"],
                "assistant_uuid": row["uuid"],
                "assistant_timestamp_utc": row["timestamp_utc"],
                "_assistant_epoch": row["epoch_ms"],
                "tool_use_id": b.get("id", ""),
                "tool_name": b.get("name", ""),
                "caller_type": caller.get("type", "") if isinstance(caller, dict) else "",
                "input_chars": len(raw),
                "input_json": _clip(raw) if preview_chars > 0 else "",
                "is_sidechain": row["is_sidechain"],
                "agent_id": row["agent_id"],
                "model": row["model"],
                "result_uuid": "",
                "result_timestamp_utc": "",
                "latency_ms": "",
                "is_error": "",
                "result_chars": "",
                "result_preview": "",
            }
        )
    return out


def tool_result_rows(
    obj: dict, src: SourceFile, row: dict, preview_chars: int
) -> list[tuple[str, dict[str, Any]]]:
    message = obj.get("message") if isinstance(obj.get("message"), dict) else {}
    out = []
    for b in _content_blocks(message):
        if b.get("type") != "tool_result":
            continue
        text = _result_text(b.get("content"))
        out.append(
            (
                b.get("tool_use_id", ""),
                {
                    "result_uuid": row["uuid"],
                    "result_timestamp_utc": row["timestamp_utc"],
                    "is_error": bool(b.get("is_error")),
                    "result_chars": len(text),
                    "result_preview": _preview(text, preview_chars),
                },
            )
        )
    return out
