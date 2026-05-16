"""Filesystem scanners for supported agent providers."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

from codecomp.ingest.cursor import IngestionCursorStore
from codecomp.ingest.normalizer import normalize_jsonl_file
from codecomp.models import NormalizedMemory


DEFAULT_PROVIDER_ROOTS = {
    "claude": Path.home() / ".claude" / "projects",
    "codex": Path.home() / ".codex" / "sessions",
    "cursor": Path.home() / ".cursor" / "projects",
}


def scan_provider(
    provider: str,
    *,
    root: Path | None = None,
    wiki_refs: list[str] | None = None,
    limit: int | None = None,
    cursor_store: IngestionCursorStore | None = None,
) -> Iterator[NormalizedMemory]:
    source_root = root or DEFAULT_PROVIDER_ROOTS.get(provider)
    if source_root is None or not source_root.exists():
        return

    emitted = 0
    for path in _jsonl_paths(source_root):
        start_offset = cursor_store.start_offset(provider, path) if cursor_store else 0
        next_offset = start_offset
        for memory in normalize_jsonl_file(
            path,
            provider=provider,
            wiki_refs=wiki_refs or ["super::"],
            start_offset=start_offset,
        ):
            yield memory
            if memory.source.offset is not None:
                next_offset = memory.source.offset + 1
            emitted += 1
            if limit is not None and emitted >= limit:
                if cursor_store:
                    cursor_store.mark_processed(provider, path, next_offset)
                    cursor_store.flush()
                return
        if cursor_store:
            cursor_store.mark_processed(provider, path, next_offset)
            cursor_store.flush()


def _jsonl_paths(root: Path) -> Iterator[Path]:
    yield from sorted(root.expanduser().rglob("*.jsonl"))
