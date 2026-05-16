"""Redis-backed raw memory store.

Redis owns normalized raw events and fast indexes. The markdown wiki remains on
disk so it can be inspected, reviewed, and versioned independently.
"""

from __future__ import annotations

import json
import time
from collections.abc import Iterable
from typing import Any

import redis

from codecomp.config import RedisSettings
from codecomp.models import NormalizedMemory, stable_hash
from codecomp.search import search_score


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
        pipe.sadd(self._idx_key("source", stable_hash(memory.source.path)), memory.id)
        pipe.zadd(self._idx_key("recent"), {memory.id: time.time()})

        if memory.source.session_id:
            pipe.sadd(self._idx_key("session", memory.source.session_id), memory.id)
        if memory.timestamp and len(memory.timestamp) >= 10:
            pipe.sadd(self._idx_key("date", memory.timestamp[:10]), memory.id)
        if memory.context.repo_root:
            pipe.sadd(self._idx_key("repo", stable_hash(memory.context.repo_root)), memory.id)
        if memory.context.cwd:
            pipe.sadd(self._idx_key("cwd", stable_hash(memory.context.cwd)), memory.id)

        for wiki_ref in memory.wiki_refs:
            pipe.sadd(self._idx_key("wiki", wiki_ref), memory.id)
            if not self.client.sismember(self._idx_key("distilled", wiki_ref), memory.id):
                pipe.sadd(self._idx_key("pending_distill", wiki_ref), memory.id)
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
        source_path: str | None = None,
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
        if source_path:
            keys.append(self._idx_key("source", stable_hash(source_path)))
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
        matches: list[tuple[int, NormalizedMemory]] = []
        for memory_id in self.list_ids(wiki=wiki, provider=provider, limit=1000):
            memory = self.get(memory_id)
            if memory is None:
                continue
            score = search_score(memory.content, query)
            if score > 0:
                matches.append((score, memory))
        return [
            memory
            for _, memory in sorted(matches, key=lambda item: item[0], reverse=True)[:limit]
        ]

    def recent(self, *, limit: int = 10, wiki: str | None = None) -> list[NormalizedMemory]:
        if limit <= 0:
            return []
        ids = self.client.zrevrange(self._idx_key("recent"), 0, max(0, limit * 5) - 1)
        memories: list[NormalizedMemory] = []
        for memory_id in ids:
            memory = self.get(memory_id)
            if memory is None:
                continue
            if wiki and wiki not in memory.wiki_refs:
                continue
            memories.append(memory)
            if len(memories) >= limit:
                break
        return memories

    def pending_distill(self, wiki: str, *, limit: int = 25) -> list[NormalizedMemory]:
        ids = sorted(self.client.smembers(self._idx_key("pending_distill", wiki)))[:limit]
        memories: list[NormalizedMemory] = []
        for memory_id in ids:
            memory = self.get(memory_id)
            if memory is not None:
                memories.append(memory)
        return memories

    def mark_distilled(self, wiki: str, memory_ids: Iterable[str]) -> int:
        ids = list(memory_ids)
        if not ids:
            return 0
        pipe = self.client.pipeline()
        pipe.srem(self._idx_key("pending_distill", wiki), *ids)
        pipe.sadd(self._idx_key("distilled", wiki), *ids)
        pipe.execute()
        return len(ids)

    def count(self) -> int:
        return int(self.client.scard(self._idx_key("all")))

    def stats(self) -> dict[str, Any]:
        return {
            "total_memories": self.count(),
            "providers": self._index_counts("provider"),
            "wikis": self._index_counts("wiki"),
            "dates": self._index_counts("date"),
            "sessions": self._index_counts("session"),
            "pending_distill": self._index_counts("pending_distill"),
            "distilled": self._index_counts("distilled"),
        }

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

    def delete_all(self) -> int:
        keys = list(self.client.scan_iter(f"{self.settings.key_prefix}:*"))
        if not keys:
            return 0
        return int(self.client.delete(*keys))

    def _raw_key(self, memory_id: str) -> str:
        return f"{self.settings.key_prefix}:raw:{memory_id}"

    def _idx_key(self, *parts: Any) -> str:
        suffix = ":".join(str(part) for part in parts)
        return f"{self.settings.key_prefix}:idx:{suffix}"

    def _index_counts(self, category: str) -> dict[str, int]:
        prefix = self._idx_key(category, "")
        counts: dict[str, int] = {}
        for key in self.client.scan_iter(f"{prefix}*"):
            name = key.removeprefix(prefix)
            counts[name] = int(self.client.scard(key))
        return dict(sorted(counts.items()))
