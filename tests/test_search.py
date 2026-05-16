from codecomp.config import CodecompConfig, RedisSettings
from codecomp.models import NormalizedMemory, SourceRef
from codecomp.storage import RedisRawMemoryStore
from codecomp.wiki.files import ensure_wiki_files, wiki_path
from codecomp.wiki.search import search_wiki_files

from tests.test_redis_store import FakeRedis


def test_wiki_search_matches_significant_terms_from_question(tmp_path):
    config = CodecompConfig(home=tmp_path / "home", redis=RedisSettings())
    ensure_wiki_files(config.wikis_dir, "opensource::codecomp")
    root = wiki_path(config.wikis_dir, "opensource::codecomp")
    (root / "pages" / "distilled.md").write_text(
        "# Distilled Knowledge\n\nDistillation reads pending Redis memories and promotes them.",
        encoding="utf-8",
    )

    results = search_wiki_files(
        config,
        "how does distill work",
        wikis=["opensource::codecomp"],
    )

    assert results
    assert results[0].path == "pages/distilled.md"
    assert results[0].score > 0


def test_raw_search_matches_significant_terms_from_question():
    store = RedisRawMemoryStore.__new__(RedisRawMemoryStore)
    store.settings = RedisSettings(instance_id="tests")
    store.client = FakeRedis()
    memory = NormalizedMemory.create(
        source=SourceRef(provider="cursor", path="/tmp/session.jsonl", offset=0),
        kind="assistant_message",
        content="Distillation uses Cognee after ingest stores raw memories in Redis.",
        wiki_refs=["opensource::codecomp"],
    )
    store.store(memory)

    results = store.search("how does distill work", wiki="opensource::codecomp")

    assert [result.id for result in results] == [memory.id]
