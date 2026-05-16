"""Provider-specific transcript normalization."""

from __future__ import annotations

import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from codecomp.ingest.context import infer_cwd_from_source_path
from codecomp.models import ExecutionContext, NormalizedMemory, SourceRef


def normalize_jsonl_file(
    path: Path,
    *,
    provider: str,
    wiki_refs: list[str],
    start_offset: int = 0,
) -> Iterator[NormalizedMemory]:
    with path.open("r", encoding="utf-8") as handle:
        for offset, line in enumerate(handle):
            if offset < start_offset:
                continue
            line = line.strip()
            if not line:
                continue
            try:
                event = json.loads(line)
            except json.JSONDecodeError:
                continue

            memory = normalize_event(
                event,
                provider=provider,
                source_path=path,
                offset=offset,
                wiki_refs=wiki_refs,
            )
            if memory is not None:
                yield memory


def normalize_event(
    event: dict[str, Any],
    *,
    provider: str,
    source_path: Path,
    offset: int,
    wiki_refs: list[str],
) -> NormalizedMemory | None:
    if provider == "claude":
        return _normalize_claude(event, source_path, offset, wiki_refs)
    if provider == "codex":
        return _normalize_codex(event, source_path, offset, wiki_refs)
    if provider == "cursor":
        return _normalize_cursor(event, source_path, offset, wiki_refs)
    return _normalize_generic(event, provider, source_path, offset, wiki_refs)


def _normalize_claude(
    event: dict[str, Any],
    source_path: Path,
    offset: int,
    wiki_refs: list[str],
) -> NormalizedMemory | None:
    message = event.get("message")
    content = _content_from_message(message) or event.get("summary")
    if not content:
        return None

    role = message.get("role") if isinstance(message, dict) else event.get("type")
    kind = "assistant_message" if role == "assistant" else "user_message" if role == "user" else "event"

    return NormalizedMemory.create(
        source=SourceRef(
            provider="claude",
            path=str(source_path),
            session_id=event.get("sessionId"),
            offset=offset,
        ),
        kind=kind,
        content=content,
        timestamp=event.get("timestamp"),
        context=ExecutionContext(
            cwd=event.get("cwd") or infer_cwd_from_source_path("claude", source_path),
            git_branch=event.get("gitBranch"),
        ),
        wiki_refs=wiki_refs,
        metadata={"provider_type": event.get("type"), "version": event.get("version")},
    )


def _normalize_codex(
    event: dict[str, Any],
    source_path: Path,
    offset: int,
    wiki_refs: list[str],
) -> NormalizedMemory | None:
    if "session_meta" in event:
        meta = event["session_meta"]
        return NormalizedMemory.create(
            source=SourceRef(
                provider="codex",
                path=str(source_path),
                session_id=meta.get("id") or meta.get("session_id"),
                offset=offset,
            ),
            kind="metadata",
            content=json.dumps(meta, sort_keys=True),
            timestamp=meta.get("timestamp"),
            context=ExecutionContext(cwd=meta.get("cwd")),
            wiki_refs=wiki_refs,
            metadata={"record_type": "session_meta"},
        )

    content = _first_text(event)
    if not content:
        return None
    turn_context = event.get("turn_context") or {}
    return NormalizedMemory.create(
        source=SourceRef(provider="codex", path=str(source_path), offset=offset),
        kind="event",
        content=content,
        timestamp=event.get("timestamp"),
        context=ExecutionContext(cwd=turn_context.get("cwd")),
        wiki_refs=wiki_refs,
        metadata={"record_keys": sorted(event.keys())},
    )


def _normalize_cursor(
    event: dict[str, Any],
    source_path: Path,
    offset: int,
    wiki_refs: list[str],
) -> NormalizedMemory | None:
    content = _content_from_message(event.get("message")) or _first_text(event)
    if not content:
        return None

    role = event.get("role")
    kind = "assistant_message" if role == "assistant" else "user_message" if role == "user" else "event"

    return NormalizedMemory.create(
        source=SourceRef(
            provider="cursor",
            path=str(source_path),
            session_id=source_path.stem,
            offset=offset,
        ),
        kind=kind,
        content=content,
        timestamp=event.get("timestamp"),
        context=ExecutionContext(
            cwd=event.get("cwd") or infer_cwd_from_source_path("cursor", source_path)
        ),
        wiki_refs=wiki_refs,
        metadata={
            "role": role,
            "cursor_project": _cursor_project_from_path(source_path),
            "record_keys": sorted(event.keys()),
        },
    )


def _normalize_generic(
    event: dict[str, Any],
    provider: str,
    source_path: Path,
    offset: int,
    wiki_refs: list[str],
) -> NormalizedMemory | None:
    content = _first_text(event)
    if not content:
        return None
    return NormalizedMemory.create(
        source=SourceRef(provider=_provider_or_unknown(provider), path=str(source_path), offset=offset),
        kind="event",
        content=content,
        timestamp=event.get("timestamp") or event.get("time"),
        context=ExecutionContext(cwd=event.get("cwd") or event.get("directory")),
        wiki_refs=wiki_refs,
        metadata={"provider": provider, "record_keys": sorted(event.keys())},
    )


def _content_from_message(message: Any) -> str | None:
    if not isinstance(message, dict):
        return None
    content = message.get("content")
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = []
        for item in content:
            if isinstance(item, dict) and isinstance(item.get("text"), str):
                parts.append(item["text"])
        return "\n".join(parts) if parts else None
    return None


def _first_text(value: Any) -> str | None:
    if isinstance(value, str):
        return value
    if isinstance(value, dict):
        for key in ("text", "content", "message", "summary"):
            result = _first_text(value.get(key))
            if result:
                return result
        return json.dumps(value, sort_keys=True)[:4000]
    if isinstance(value, list):
        parts = [_first_text(item) for item in value]
        return "\n".join(part for part in parts if part)
    return None


def _provider_or_unknown(provider: str) -> str:
    if provider in {"claude", "codex", "cursor", "opencode"}:
        return provider
    return "unknown"


def _cursor_project_from_path(source_path: Path) -> str | None:
    parts = source_path.parts
    if "projects" not in parts:
        return None
    idx = parts.index("projects")
    if idx + 1 >= len(parts):
        return None
    return parts[idx + 1]
