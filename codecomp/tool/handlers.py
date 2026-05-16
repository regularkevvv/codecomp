"""Stable JSON tool handlers for coding agents."""

from __future__ import annotations

from typing import Any

from codecomp.config import CodecompConfig
from codecomp.storage import RedisRawMemoryStore
from codecomp.wiki import WikiRegistry
from codecomp.wiki.search import search_wiki_files


TOOLS = [
    "active_wikis",
    "search_wiki",
    "search_raw",
    "get_memory",
]


def handle_tool_call(config: CodecompConfig, name: str, arguments: dict[str, Any]) -> Any:
    registry = WikiRegistry(config)

    if name == "active_wikis":
        cwd = arguments.get("cwd")
        return [record.__dict__ for record in registry.active_for_cwd(cwd)]

    if name == "search_wiki":
        query = _required(arguments, "query")
        cwd = arguments.get("cwd")
        requested_wiki = arguments.get("wiki")
        active = [record.ref for record in registry.active_for_cwd(cwd)]
        wikis = [requested_wiki] if requested_wiki else active
        return [result.__dict__ for result in search_wiki_files(config, query, wikis=wikis)]

    if name == "search_raw":
        query = _required(arguments, "query")
        store = RedisRawMemoryStore(config.redis)
        results = store.search(
            query,
            wiki=arguments.get("wiki"),
            provider=arguments.get("provider"),
            limit=int(arguments.get("limit", 10)),
        )
        return [memory.to_dict() for memory in results]

    if name == "get_memory":
        store = RedisRawMemoryStore(config.redis)
        memory = store.get(_required(arguments, "id"))
        return None if memory is None else memory.to_dict()

    raise ValueError(f"Unknown tool: {name}")


def _required(arguments: dict[str, Any], name: str) -> str:
    value = arguments.get(name)
    if not isinstance(value, str) or not value:
        raise ValueError(f"Missing required argument: {name}")
    return value
