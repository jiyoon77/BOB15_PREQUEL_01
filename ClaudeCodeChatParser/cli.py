"""Claude Code 대화 로그 -> CSV 파서 CLI.

  python -m ClaudeCodeChatParser --root ~/.claude --out ./out

원본은 절대 쓰지 않는다. 읽기 전용으로 열고, 파싱 전후 SHA-256을
비교해 무결성 결과를 sources.csv에 남긴다.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import __version__
from .aggregate import HISTORY_COLUMNS, SESSION_COLUMNS, summarize_sessions
from .csvout import SOURCE_COLUMNS, source_rows, write_csv
from .records import (
    MESSAGE_COLUMNS,
    TOOL_COLUMNS,
    ACTOR_ASSISTANT,
    ACTOR_TOOL_RESULT,
    iter_records,
    message_row,
    parse_ts,
    tool_result_rows,
    tool_use_rows,
)
from .scanner import ScanResult, default_root, scan


def _history_rows(src, preview_chars: int) -> list[dict]:
    rows = []
    for line_no, obj in iter_records(src):
        ts_utc, epoch_ms = parse_ts(obj.get("timestamp"))
        display = obj.get("display") or ""
        pasted = obj.get("pastedContents")
        rows.append(
            {
                "source_file": src.relpath,
                "line_no": line_no,
                "timestamp_utc": ts_utc,
                "epoch_ms": epoch_ms,
                "session_id": obj.get("sessionId", ""),
                "project": obj.get("project", ""),
                "display_chars": len(display),
                "n_pasted": len(pasted) if isinstance(pasted, (dict, list)) else 0,
                "display": " ".join(display.split())[:preview_chars]
                if preview_chars > 0
                else "",
            }
        )
    return rows


def _parse(result: ScanResult, preview_chars: int):
    messages: list[dict] = []
    tools: list[dict] = []
    history: list[dict] = []

    for src in result.sources:
        if src.kind == "history":
            history.extend(_history_rows(src, preview_chars))
            src.rehash()
            continue

        # tool_use는 assistant 객체에, 결과는 뒤따르는 user 객체에 있다.
        pending: dict[str, dict] = {}
        for line_no, obj in iter_records(src):
            row = message_row(obj, src, line_no, preview_chars)
            messages.append(row)

            if row["actor"] == ACTOR_ASSISTANT:
                for t in tool_use_rows(obj, src, row, preview_chars):
                    tools.append(t)
                    if t["tool_use_id"]:
                        pending[t["tool_use_id"]] = t
            elif row["actor"] == ACTOR_TOOL_RESULT:
                for tool_use_id, fields in tool_result_rows(
                    obj, src, row, preview_chars
                ):
                    target = pending.pop(tool_use_id, None)
                    if target is None:
                        continue
                    target.update(fields)
                    start, end = target.pop("_assistant_epoch", ""), row["epoch_ms"]
                    if start and end:
                        target["latency_ms"] = int(end) - int(start)
        src.rehash()

    messages.sort(key=lambda r: (r["timestamp_utc"], r["source_file"], r["line_no"]))
    history.sort(key=lambda r: (r["epoch_ms"], r["line_no"]))
    return messages, tools, history


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="ClaudeCodeChatParser",
        description="Claude Code 대화 로그(JSONL)를 분석해 CSV로 저장한다.",
    )
    p.add_argument(
        "--root",
        type=Path,
        default=None,
        help="Claude 설정 디렉터리 (기본: $CLAUDE_CONFIG_DIR 또는 ~/.claude)",
    )
    p.add_argument("--out", type=Path, default=Path("out"), help="CSV 출력 디렉터리")
    p.add_argument(
        "--preview-chars",
        type=int,
        default=200,
        help="본문 미리보기 최대 길이. 0이면 본문을 일절 기록하지 않는다.",
    )
    p.add_argument(
        "--no-history",
        action="store_true",
        help="~/.claude/history.jsonl 을 수집 대상에서 제외",
    )
    p.add_argument("--encoding", default="utf-8-sig", help="CSV 인코딩")
    p.add_argument("--version", action="version", version=f"ClaudeCodeChatParser {__version__}")
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    root = (args.root or default_root()).expanduser()

    if not root.is_dir():
        print(f"[!] 디렉터리를 찾을 수 없습니다: {root}", file=sys.stderr)
        return 2

    print(f"[*] 수집 대상: {root}")
    result = scan(root, include_history=not args.no_history)
    if not result.sources:
        print("[!] JSONL 로그를 찾지 못했습니다.", file=sys.stderr)
        return 1
    print(f"[*] 파일 {len(result.sources)}개 발견, SHA-256 산출 완료")

    messages, tools, history = _parse(result, args.preview_chars)
    sessions = summarize_sessions(messages, tools)

    out = args.out
    enc = args.encoding
    written = [
        ("messages.csv", write_csv(out / "messages.csv", MESSAGE_COLUMNS, messages, enc)),
        ("tool_calls.csv", write_csv(out / "tool_calls.csv", TOOL_COLUMNS, tools, enc)),
        ("sessions.csv", write_csv(out / "sessions.csv", SESSION_COLUMNS, sessions, enc)),
        ("prompts.csv", write_csv(out / "prompts.csv", HISTORY_COLUMNS, history, enc)),
        (
            "sources.csv",
            write_csv(out / "sources.csv", SOURCE_COLUMNS, source_rows(result.sources), enc),
        ),
    ]
    for name, count in written:
        print(f"[+] {out / name}  ({count} rows)")

    tampered = [s for s in result.sources if not s.integrity_ok]
    errors = sum(s.parse_errors for s in result.sources)
    if errors:
        print(f"[!] 파싱 불가 라인 {errors}개 (sources.csv의 parse_errors 참고)")
    if tampered:
        print(
            f"[!] 경고: 분석 중 해시가 변경된 파일 {len(tampered)}개. "
            "세션이 실행 중이면 로그가 계속 append 됩니다.",
            file=sys.stderr,
        )
        return 3
    print("[*] 무결성 검증 통과 (파싱 전후 SHA-256 일치)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
