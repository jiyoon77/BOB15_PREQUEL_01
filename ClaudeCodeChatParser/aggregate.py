"""메시지 행 -> 세션 단위 타임라인 집계."""

from __future__ import annotations

from typing import Any, Iterable

from .records import (
    ACTOR_ASSISTANT,
    ACTOR_META,
    ACTOR_TOOL_RESULT,
    ACTOR_USER_PROMPT,
)

SESSION_COLUMNS = [
    "first_timestamp_utc", "last_timestamp_utc", "duration_sec",
    "n_user_prompts", "n_assistant", "n_tool_calls", "n_tool_errors",
    "models", "total_tokens", "input_tokens", "output_tokens",
    "cache_creation_input_tokens", "cache_read_input_tokens",
    "n_records", "n_tool_results", "n_meta", "n_sidechain",
    "session_id", "versions", "git_branches", "entrypoints",
    "project_dir", "n_files", "cwds", "source_files",
    "first_user_prompt",
]

HISTORY_COLUMNS = [
    "timestamp_utc", "project", "session_id",
    "display_chars", "n_pasted",
    "source_file", "line_no", "epoch_ms",
    "display",
]


def _join(values: Iterable[str]) -> str:
    return "|".join(sorted({v for v in values if v}))


def _sum(rows: list[dict], key: str) -> int:
    """토큰 컬럼은 usage가 없으면 빈 문자열이다."""
    return sum(r[key] for r in rows if isinstance(r[key], int))


def summarize_sessions(rows: list[dict], tool_rows: list[dict]) -> list[dict[str, Any]]:
    tools_by_session: dict[str, list[dict]] = {}
    for t in tool_rows:
        tools_by_session.setdefault(t["session_id"], []).append(t)

    grouped: dict[str, list[dict]] = {}
    for r in rows:
        grouped.setdefault(r["session_id"], []).append(r)

    sessions = []
    for session_id, group in grouped.items():
        stamps = sorted(int(r["epoch_ms"]) for r in group if r["epoch_ms"])
        first_ts = min((r["timestamp_utc"] for r in group if r["timestamp_utc"]), default="")
        last_ts = max((r["timestamp_utc"] for r in group if r["timestamp_utc"]), default="")
        duration = round((stamps[-1] - stamps[0]) / 1000, 3) if len(stamps) >= 2 else 0.0

        prompts = [r for r in group if r["actor"] == ACTOR_USER_PROMPT]
        tools = tools_by_session.get(session_id, [])

        sessions.append(
            {
                "session_id": session_id,
                "project_dir": _join(r["project_dir"] for r in group),
                "source_files": _join(r["source_file"] for r in group),
                "n_files": len({r["source_file"] for r in group}),
                "first_timestamp_utc": first_ts,
                "last_timestamp_utc": last_ts,
                "duration_sec": duration,
                "n_records": len(group),
                "n_user_prompts": len(prompts),
                "n_assistant": sum(1 for r in group if r["actor"] == ACTOR_ASSISTANT),
                "n_tool_results": sum(1 for r in group if r["actor"] == ACTOR_TOOL_RESULT),
                "n_meta": sum(1 for r in group if r["actor"] == ACTOR_META),
                "n_sidechain": sum(1 for r in group if r["is_sidechain"]),
                "n_tool_calls": len(tools),
                "n_tool_errors": sum(1 for t in tools if t["is_error"] is True),
                "models": _join(r["model"] for r in group),
                "versions": _join(r["version"] for r in group),
                "cwds": _join(r["cwd"] for r in group),
                "git_branches": _join(r["git_branch"] for r in group),
                "entrypoints": _join(r["entrypoint"] for r in group),
                "input_tokens": _sum(group, "input_tokens"),
                "output_tokens": _sum(group, "output_tokens"),
                "cache_creation_input_tokens": _sum(group, "cache_creation_input_tokens"),
                "cache_read_input_tokens": _sum(group, "cache_read_input_tokens"),
                "total_tokens": _sum(group, "total_tokens"),
                "first_user_prompt": min(
                    prompts, key=lambda r: r["epoch_ms"] or "9" * 20, default={}
                ).get("text_preview", ""),
            }
        )

    sessions.sort(key=lambda s: (s["first_timestamp_utc"], s["session_id"]))
    return sessions
