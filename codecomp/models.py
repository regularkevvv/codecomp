"""Shared data contracts between providers, Redis, Cognee, and wikis."""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal


Provider = Literal["claude", "codex", "cursor", "opencode", "unknown"]
MemoryKind = Literal[
    "metadata",
    "user_message",
    "assistant_message",
    "tool_call",
    "tool_result",
    "summary",
    "event",
]


def utc_now_iso() -> str:
    return datetime.now(UTC).isoformat()


def stable_hash(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class SourceRef:
    provider: Provider
    path: str
    session_id: str | None = None
    offset: int | None = None
    raw_id: str | None = None


@dataclass(frozen=True)
class ExecutionContext:
    cwd: str | None = None
    repo_root: str | None = None
    git_branch: str | None = None
    project_name: str | None = None
    language_hints: list[str] = field(default_factory=list)

    @classmethod
    def from_cwd(cls, cwd: str | None) -> "ExecutionContext":
        if cwd is None:
            return cls()
        return cls(cwd=str(Path(cwd).expanduser()))


@dataclass(frozen=True)
class NormalizedMemory:
    """Provider-neutral raw memory event stored in Redis."""

    id: str
    source: SourceRef
    kind: MemoryKind
    content: str
    timestamp: str | None = None
    context: ExecutionContext = field(default_factory=ExecutionContext)
    wiki_refs: list[str] = field(default_factory=list)
    tags: list[str] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)
    ingested_at: str = field(default_factory=utc_now_iso)

    @classmethod
    def create(
        cls,
        *,
        source: SourceRef,
        kind: MemoryKind,
        content: str,
        timestamp: str | None = None,
        context: ExecutionContext | None = None,
        wiki_refs: list[str] | None = None,
        tags: list[str] | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> "NormalizedMemory":
        identity = json.dumps(
            {
                "provider": source.provider,
                "path": source.path,
                "session_id": source.session_id,
                "offset": source.offset,
                "content_hash": stable_hash(content),
            },
            sort_keys=True,
        )
        return cls(
            id=stable_hash(identity),
            source=source,
            kind=kind,
            content=content,
            timestamp=timestamp,
            context=context or ExecutionContext(),
            wiki_refs=wiki_refs or ["super::"],
            tags=tags or [],
            metadata=metadata or {},
        )

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "NormalizedMemory":
        return cls(
            id=data["id"],
            source=SourceRef(**data["source"]),
            kind=data["kind"],
            content=data["content"],
            timestamp=data.get("timestamp"),
            context=ExecutionContext(**data.get("context", {})),
            wiki_refs=list(data.get("wiki_refs") or ["super::"]),
            tags=list(data.get("tags") or []),
            metadata=dict(data.get("metadata") or {}),
            ingested_at=data.get("ingested_at") or utc_now_iso(),
        )
