"""대상 JSONL 탐색 및 무결성 해시 산출.

원본은 읽기 전용으로만 열고, 파싱 전후 SHA-256을 비교해 분석 중
원본이 변경되지 않았음을 입증한다.
"""

from __future__ import annotations

import hashlib
import os
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

_CHUNK = 1024 * 1024

# <session-uuid>/subagents/agent-<agentId>.jsonl
_AGENT_FILE = re.compile(r"^agent-(?P<agent_id>.+)$")
_UUID = re.compile(
    r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$", re.I
)


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(_CHUNK), b""):
            h.update(chunk)
    return h.hexdigest()


def _utc(ts: float) -> str:
    return f"{datetime.fromtimestamp(ts, timezone.utc):%Y-%m-%d %H:%M:%S}"


@dataclass
class SourceFile:
    """수집 대상 파일 하나와 그 무결성 정보."""

    path: Path
    root: Path
    kind: str  # "session" | "subagent" | "history"
    project_dir: str = ""
    session_id: str = ""
    agent_id: str = ""
    size_bytes: int = 0
    mtime_utc: str = ""
    sha256_before: str = ""
    sha256_after: str = ""
    record_count: int = 0
    parse_errors: int = 0

    @property
    def relpath(self) -> str:
        try:
            return self.path.relative_to(self.root).as_posix()
        except ValueError:
            return self.path.as_posix()

    @property
    def integrity_ok(self) -> bool:
        """파싱 전후 해시가 같아야 한다. 다르면 분석 중 원본이 변경된 것."""
        return bool(self.sha256_before) and self.sha256_before == self.sha256_after

    def stat_and_hash(self) -> None:
        st = self.path.stat()
        self.size_bytes = st.st_size
        self.mtime_utc = _utc(st.st_mtime)
        self.sha256_before = sha256_file(self.path)

    def rehash(self) -> None:
        self.sha256_after = sha256_file(self.path)


@dataclass
class ScanResult:
    root: Path
    sources: list[SourceFile] = field(default_factory=list)

    @property
    def sessions(self) -> list[SourceFile]:
        return [s for s in self.sources if s.kind in ("session", "subagent")]


def _classify(path: Path, projects_dir: Path) -> tuple[str, str, str, str]:
    """(kind, project_dir, session_id, agent_id)를 경로에서 추론한다."""
    rel = path.relative_to(projects_dir)
    parts = rel.parts
    project_dir = parts[0] if parts else ""
    stem = path.stem

    if len(parts) >= 3 and parts[-2] == "subagents":
        m = _AGENT_FILE.match(stem)
        return "subagent", project_dir, parts[-3], (m.group("agent_id") if m else stem)

    session_id = stem if _UUID.match(stem) else ""
    return "session", project_dir, session_id, ""


def scan(root: Path, include_history: bool = True) -> ScanResult:
    """~/.claude 아래에서 대화 로그 JSONL을 모두 찾아 해시까지 채운다."""
    root = root.expanduser().resolve()
    result = ScanResult(root=root)
    projects_dir = root / "projects"

    if projects_dir.is_dir():
        for path in sorted(projects_dir.rglob("*.jsonl")):
            if not path.is_file():
                continue
            kind, project_dir, session_id, agent_id = _classify(path, projects_dir)
            src = SourceFile(
                path=path,
                root=root,
                kind=kind,
                project_dir=project_dir,
                session_id=session_id,
                agent_id=agent_id,
            )
            src.stat_and_hash()
            result.sources.append(src)

    history = root / "history.jsonl"
    if include_history and history.is_file():
        src = SourceFile(path=history, root=root, kind="history")
        src.stat_and_hash()
        result.sources.append(src)

    return result


def default_root() -> Path:
    """CLAUDE_CONFIG_DIR 환경변수를 존중하되 기본값은 ~/.claude."""
    env = os.environ.get("CLAUDE_CONFIG_DIR")
    return Path(env) if env else Path.home() / ".claude"
