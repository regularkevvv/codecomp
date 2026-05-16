from codecomp.config import RedisSettings
from codecomp.models import NormalizedMemory, SourceRef
from codecomp.storage import RedisRawMemoryStore


def test_redis_key_generation_is_namespaced_by_instance():
    store = RedisRawMemoryStore.__new__(RedisRawMemoryStore)
    store.settings = RedisSettings(url="redis://localhost:6379/7", instance_id="tests")

    assert store._raw_key("memory-1") == "codecomp:tests:raw:memory-1"
    assert store._idx_key("wiki", "coding::codecomp") == "codecomp:tests:idx:wiki:coding::codecomp"


class FakePipeline:
    def __init__(self, client):
        self.client = client

    def set(self, key, value):
        self.client.values[key] = value

    def sadd(self, key, *values):
        self.client.sets.setdefault(key, set()).update(values)

    def srem(self, key, *values):
        self.client.sets.setdefault(key, set()).difference_update(values)

    def zadd(self, key, mapping):
        self.client.zsets.setdefault(key, {}).update(mapping)

    def execute(self):
        return []


class FakeRedis:
    def __init__(self):
        self.values = {}
        self.sets = {}
        self.zsets = {}

    def pipeline(self):
        return FakePipeline(self)

    def get(self, key):
        return self.values.get(key)

    def smembers(self, key):
        return self.sets.get(key, set())

    def sinter(self, keys):
        sets = [self.sets.get(key, set()) for key in keys]
        if not sets:
            return set()
        return set.intersection(*sets)

    def sismember(self, key, value):
        return value in self.sets.get(key, set())

    def scard(self, key):
        return len(self.sets.get(key, set()))

    def zrevrange(self, key, start, end):
        items = sorted(self.zsets.get(key, {}).items(), key=lambda item: item[1], reverse=True)
        return [item[0] for item in items[start : end + 1]]

    def scan_iter(self, pattern):
        prefix = pattern.removesuffix("*")
        keys = set(self.sets).union(self.values).union(self.zsets)
        for key in sorted(keys):
            if key.startswith(prefix):
                yield key

    def delete(self, *keys):
        removed = 0
        for key in keys:
            for mapping in (self.values, self.sets, self.zsets):
                if key in mapping:
                    del mapping[key]
                    removed += 1
        return removed


def test_store_tracks_pending_and_distilled_by_wiki():
    store = RedisRawMemoryStore.__new__(RedisRawMemoryStore)
    store.settings = RedisSettings(instance_id="tests")
    store.client = FakeRedis()
    memory = NormalizedMemory.create(
        source=SourceRef(provider="cursor", path="/tmp/session.jsonl", offset=0),
        kind="user_message",
        content="remember this",
        wiki_refs=["super::", "opensource::codecomp"],
    )

    store.store(memory)

    assert [item.id for item in store.pending_distill("opensource::codecomp")] == [memory.id]
    assert store.mark_distilled("opensource::codecomp", [memory.id]) == 1
    assert store.pending_distill("opensource::codecomp") == []
    stats = store.stats()
    assert stats["distilled"]["opensource::codecomp"] == 1


def test_delete_all_removes_only_codecomp_prefix_keys():
    store = RedisRawMemoryStore.__new__(RedisRawMemoryStore)
    store.settings = RedisSettings(instance_id="tests")
    store.client = FakeRedis()
    store.client.values["codecomp:tests:raw:1"] = "value"
    store.client.sets["codecomp:tests:idx:all"] = {"1"}
    store.client.values["other:key"] = "value"

    assert store.delete_all() == 2
    assert "other:key" in store.client.values
