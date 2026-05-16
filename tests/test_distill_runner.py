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
    def __init__(self, *, config, wiki_ref, target_wikis, skills_root, model):
        self.wiki_ref = wiki_ref
        self.target_wikis = target_wikis

    def distill(self, memories):
        return DistillationResult(
            wiki=self.wiki_ref,
            dataset=f"codecomp::{self.wiki_ref}",
            memories_processed=len(memories),
            summary="## Planned Wiki Writes",
            markdown_paths={"writes": [{"page": "/tmp/page.md"}]},
            cognee_status="remembered",
            accepted_writes=[
                {
                    "wiki_ref": self.wiki_ref,
                    "page_path": "pages/workflows.md",
                    "operation": "append",
                    "markdown": "- Use uv.",
                    "source_memory_ids": [memory.id for memory in memories],
                    "reason": "Project workflow.",
                },
                {
                    "wiki_ref": "opensource",
                    "page_path": "pages/workflows.md",
                    "operation": "append",
                    "markdown": "- Prefer scoped package tooling notes.",
                    "source_memory_ids": [memory.id for memory in memories],
                    "reason": "Reusable open-source workflow.",
                },
            ],
            written_wikis=[self.wiki_ref, "opensource"],
        )


def test_distill_wiki_marks_memories_after_cognee_success(monkeypatch, tmp_path):
    config = CodecompConfig(home=tmp_path / "home", redis=RedisSettings())
    fake_store = FakeStore(config.redis)

    monkeypatch.setattr(runner, "RedisRawMemoryStore", lambda _settings: fake_store)
    monkeypatch.setattr(runner, "CogneeDistiller", FakeDistiller)

    result = runner.distill_wiki(config, wiki_ref="opensource::codecomp")

    assert result["cognee_status"] == "remembered"
    assert result["target_wikis"] == ["super::", "opensource", "opensource::codecomp"]
    assert result["marked_distilled"] == {"opensource": 1, "opensource::codecomp": 1}
    assert result["pending_remaining"] == 0


def test_hierarchy_targets_include_super_parents_and_specific():
    assert runner.hierarchy_targets("opensource::codecomp") == [
        "super::",
        "opensource",
        "opensource::codecomp",
    ]
