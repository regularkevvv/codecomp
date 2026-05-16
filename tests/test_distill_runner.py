from codecomp.config import CodecompConfig, RedisSettings
from codecomp.distill.cognee_adapter import DistillationResult
from codecomp.distill import runner
from codecomp.models import NormalizedMemory, SourceRef


class FakeStore:
    def __init__(self, _settings):
        self.memory = NormalizedMemory.create(
            source=SourceRef(provider="cursor", path="/tmp/session.jsonl", offset=0),
            kind="user_message",
            content="remember uv workflows",
            wiki_refs=["opensource::codecomp"],
        )
        self.marked = []

    def pending_distill(self, wiki_ref, *, limit=25):
        if self.marked:
            return []
        return [self.memory]

    def mark_distilled(self, wiki_ref, memory_ids):
        self.marked.extend(memory_ids)
        return len(memory_ids)


class FakeDistiller:
    def __init__(self, *, config, wiki_ref, skills_root, model):
        self.wiki_ref = wiki_ref

    def distill(self, memories):
        return DistillationResult(
            wiki=self.wiki_ref,
            dataset=f"codecomp::{self.wiki_ref}",
            memories_processed=len(memories),
            summary="## Durable Facts\n\n- Use uv.",
            markdown_paths={"page": "/tmp/page.md"},
            cognee_status="remembered",
        )


def test_distill_wiki_marks_memories_after_cognee_success(monkeypatch, tmp_path):
    config = CodecompConfig(home=tmp_path / "home", redis=RedisSettings())
    fake_store = FakeStore(config.redis)

    monkeypatch.setattr(runner, "RedisRawMemoryStore", lambda _settings: fake_store)
    monkeypatch.setattr(runner, "CogneeDistiller", FakeDistiller)

    result = runner.distill_wiki(config, wiki_ref="opensource::codecomp")

    assert result["cognee_status"] == "remembered"
    assert result["marked_distilled"] == 1
    assert result["pending_remaining"] == 0
