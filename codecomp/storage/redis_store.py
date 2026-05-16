"""Redis-backed raw memory store.

Redis owns normalized raw events and fast indexes. The markdown wiki remains on
disk so it can be inspected, reviewed, and versioned independently.
"""

from __future__ import annotations

import json
from collections.abc import Iterable
from typing import Any

import redis

from codecomp.config import RedisSettings
from codecomp.models import NormalizedMemory, stable_hash


class RedisRawMemoryStore:
    def __init__(self, settings: RedisSettings):
        self.settings = settings
        self.client = redis.Redis.from_url(settings.url, decode_responses=True)

    def ping(self) -> bool:
        return bool(self.client.ping())

    def store(self, memory: NormalizedMemory) -> str:
        payload = json.dumps(memory.to_dict(), sort_keys=True)
        pipe = self.client.pipeline()
        pipe.set(self._raw_key(memory.id), payload)
        pipe.sadd(self._idx_key("all"), memory.id)
        pipe.sadd(self._idx_key("provider", memory.source.provider), memory.id)

        if memory.source.session_id:
            pipe.sadd(self._idx_key("session", memory.source.session_id), memory.id)
        if memory.context.repo_root:
            pipe.sadd(self._idx_key("repo", stable_hash(memory.context.repo_root)), memory.id)
        if memory.context.cwd:
            pipe.sadd(self._idx_key("cwd", stable_hash(memory.context.cwd)), memory.id)

        for wiki_ref in memory.wiki_refs:
            pipe.sadd(self._idx_key("wiki", wiki_ref), memory.id)
        for tag in memory.tags:
            pipe.sadd(self._idx_key("tag", tag), memory.id)

        pipe.execute()
        return memory.id

    def get(self, memory_id: str) -> NormalizedMemory | None:
        payload = self.client.get(self._raw_key(memory_id))
        if payload is None:
            return None
        return NormalizedMemory.from_dict(json.loads(payload))

    def list_ids(
        self,
        *,
        wiki: str | None = None,
        provider: str | None = None,
        session_id: str | None = None,
        tag: str | None = None,
        limit: int = 100,
    ) -> list[str]:
        keys = [self._idx_key("all")]
        if wiki:
            keys.append(self._idx_key("wiki", wiki))
        if provider:
            keys.append(self._idx_key("provider", provider))
        if session_id:
            keys.append(self._idx_key("session", session_id))
        if tag:
            keys.append(self._idx_key("tag", tag))

        if len(keys) == 1:
            ids = self.client.smembers(keys[0])
        else:
            ids = self.client.sinter(keys)

        return sorted(ids)[:limit]

    def search(
        self,
        query: str,
        *,
        wiki: str | None = None,
        provider: str | None = None,
        limit: int = 10,
    ) -> list[NormalizedMemory]:
        needle = query.casefold()
        matches: list[NormalizedMemory] = []
        for memory_id in self.list_ids(wiki=wiki, provider=provider, limit=1000):
            memory = self.get(memory_id)
            if memory is None:
                continue
            if needle in memory.content.casefold():
                matches.append(memory)
            if len(matches) >= limit:
                break
        return matches

    def attach_wikis(self, memory_ids: Iterable[str], wiki_refs: Iterable[str]) -> int:
        count = 0
        refs = list(wiki_refs)
        for memory_id in memory_ids:
            memory = self.get(memory_id)
            if memory is None:
                continue
            merged = sorted(set(memory.wiki_refs).union(refs))
            updated = NormalizedMemory.from_dict({**memory.to_dict(), "wiki_refs": merged})
            self.store(updated)
            count += 1
        return count

    def _raw_key(self, memory_id: str) -> str:
        return f"{self.settings.key_prefix}:raw:{memory_id}"

    def _idx_key(self, *parts: Any) -> str:
        suffix = ":".join(str(part) for part in parts)
        return f"{self.settings.key_prefix}:idx:{suffix}"
