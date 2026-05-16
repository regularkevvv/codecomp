"""Server-side orchestration for scan -> normalize -> Redis."""

from __future__ import annotations

from pathlib import Path

from codecomp.config import CodecompConfig
from codecomp.ingest import scan_provider
from codecomp.storage import RedisRawMemoryStore
from codecomp.wiki import WikiRegistry


def run_once(
    config: CodecompConfig,
    *,
    provider: str,
    root: Path | None = None,
    cwd: str | None = None,
    limit: int | None = None,
) -> int:
    """Run one ingestion pass for a provider.

    The long-running daemon will call this repeatedly with cursors and file
    watching. For the first implementation this gives us a testable unit.
    """

    registry = WikiRegistry(config)
    active_wikis = [record.ref for record in registry.active_for_cwd(cwd)]
    store = RedisRawMemoryStore(config.redis)

    count = 0
    for memory in scan_provider(provider, root=root, wiki_refs=active_wikis, limit=limit):
        store.store(memory)
        count += 1
    return count
