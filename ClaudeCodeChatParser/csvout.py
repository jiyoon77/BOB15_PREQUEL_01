"""CSV 출력. 기본 인코딩은 utf-8-sig — BOM이 없으면 Excel이 한글을 깨뜨린다."""

from __future__ import annotations

import csv
from pathlib import Path
from typing import Any, Sequence

SOURCE_COLUMNS = [
    "relpath", "kind", "integrity_ok", "record_count", "parse_errors",
    "size_bytes", "mtime_utc", "session_id", "agent_id", "project_dir",
    "sha256_before", "sha256_after", "abspath",
]


def _cell(value: Any) -> Any:
    # Excel은 소문자 true/false를 문자열로, 대문자 TRUE/FALSE를 불리언으로 읽는다.
    if isinstance(value, bool):
        return "TRUE" if value else "FALSE"
    if value is None:
        return ""
    return value


def write_csv(
    path: Path,
    columns: Sequence[str],
    rows: Sequence[dict],
    encoding: str = "utf-8-sig",
) -> int:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding=encoding, newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(columns), extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow({c: _cell(row.get(c)) for c in columns})
    return len(rows)


def source_rows(sources) -> list[dict]:
    return [
        {
            "relpath": s.relpath,
            "abspath": str(s.path),
            "kind": s.kind,
            "project_dir": s.project_dir,
            "session_id": s.session_id,
            "agent_id": s.agent_id,
            "size_bytes": s.size_bytes,
            "mtime_utc": s.mtime_utc,
            "record_count": s.record_count,
            "parse_errors": s.parse_errors,
            "sha256_before": s.sha256_before,
            "sha256_after": s.sha256_after,
            "integrity_ok": s.integrity_ok,
        }
        for s in sources
    ]
