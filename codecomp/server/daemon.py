"""Server-side orchestration for scan -> normalize -> Redis."""

from __future__ import annotations

from pathlib import Path

from codecomp.config import CodecompConfig
from codecomp.ingest import scan_provider
from codecomp.ingest.cursor import IngestionCursorStore
from codecomp.ingest.scanner import DEFAULT_PROVIDER_ROOTS
from codecomp.models import NormalizedMemory
from codecomp.storage import RedisRawMemoryStore
from codecomp.wiki import WikiRegistry


def run_once(
    config: CodecompConfig,
    *,
    provider: str = "all",
    root: Path | None = None,
    cwd: str | None = None,
    limit: int | None = None,
) -> int:
    """Run one ingestion pass for a provider.

    The long-running daemon will call this repeatedly with cursors and file
    watching. For the first implementation this gives us a testable unit.
    """

    registry = WikiRegistry(config)
    store = RedisRawMemoryStore(config.redis)
    cursor_store = IngestionCursorStore(config.ingestion_cursors_path)

    count = 0
    for current_provider in _providers(provider):
        provider_root = root if provider != "all" else None
        remaining = None if limit is None else max(0, limit - count)
        if remaining == 0:
            break

        for memory in scan_provider(
            current_provider,
            root=provider_root,
            wiki_refs=["super::"],
            limit=remaining,
            cursor_store=cursor_store,
        ):
            mapped = _attach_active_wikis(memory, registry, fallback_cwd=cwd)
            store.store(mapped)
            count += 1
    cursor_store.flush()
    return count


def _providers(provider: str) -> list[str]:
    if provider == "all":
        return list(DEFAULT_PROVIDER_ROOTS)
    return [provider]


def _attach_active_wikis(
    memory: NormalizedMemory,
    registry: WikiRegistry,
    *,
    fallback_cwd: str | None,
) -> NormalizedMemory:
    cwd = memory.context.cwd or fallback_cwd
    wiki_refs = sorted(
        set(memory.wiki_refs).union(record.ref for record in registry.active_for_cwd(cwd))
    )
    return NormalizedMemory.from_dict({**memory.to_dict(), "wiki_refs": wiki_refs})
