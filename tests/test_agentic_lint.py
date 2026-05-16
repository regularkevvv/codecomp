from codecomp.config import CodecompConfig, RedisSettings
from codecomp.lint import agentic as agentic_lint
from codecomp.models import NormalizedMemory, SourceRef
from codecomp.wiki.files import wiki_path
from codecomp.wiki.registry import WikiRegistry


class FakeStore:
    def __init__(self, _settings):
        self.memory = NormalizedMemory.create(
            source=SourceRef(provider="cursor", path="/tmp/session.jsonl", offset=0),
            kind="assistant_message",
            content="The wiki has duplicate stale workflow notes.",
            wiki_refs=["opensource::codecomp"],
        )

    def recent(self, *, limit=20, wiki=None):
        return [self.memory]


class FakeOpenAI:
    def __init__(self):
        self.chat = FakeChat()


class FakeChat:
    def __init__(self):
        self.completions = FakeCompletions()


class FakeCompletions:
    def create(self, **_kwargs):
        memory_id = FakeStore(None).memory.id
        return type(
            "Response",
            (),
            {
                "choices": [
                    type(
                        "Choice",
                        (),
                        {
                            "message": type(
                                "Message",
                                (),
                                {
                                    "content": (
                                        "{"
                                        '"actions": ['
                                        "{"
                                        '"wiki_ref": "opensource::codecomp",'
                                        '"page_path": "pages/overview.md",'
                                        '"operation": "update",'
                                        '"markdown": "# Overview\\n\\nCleaned durable memory.",'
                                        f'"source_memory_ids": ["{memory_id}"],'
                                        '"reason": "Merge duplicate workflow notes."'
                                        "}"
                                        "]"
                                        "}"
                                    )
                                },
                            )()
                        },
                    )()
                ]
            },
        )()


def test_agentic_lint_updates_wiki_and_remembers_cleanup(monkeypatch, tmp_path):
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    remembered = []
    config = CodecompConfig(home=tmp_path / "home", redis=RedisSettings())
    registry = WikiRegistry(config)
    registry.create("opensource::codecomp", root=str(tmp_path))
    root = wiki_path(config.wikis_dir, "opensource::codecomp")
    (root / "pages" / "overview.md").write_text(
        "# Overview\n\nDuplicate stale workflow.\n",
        encoding="utf-8",
    )

    monkeypatch.setattr(agentic_lint, "RedisRawMemoryStore", FakeStore)
    monkeypatch.setattr(agentic_lint, "OpenAI", FakeOpenAI)
    monkeypatch.setattr(
        agentic_lint,
        "_ask_cognee",
        lambda query, dataset, top_k: ("Clean duplicates.", "ok", None),
    )
    monkeypatch.setattr(
        agentic_lint,
        "_remember_lint_cleanup",
        lambda config, wiki_ref, dataset, actions: remembered.extend(actions),
    )

    result = agentic_lint.agentic_lint_wiki(
        config,
        "opensource::codecomp",
        max_iterations=1,
    )

    assert result.cognee_status == "ok"
    assert result.applied
    assert remembered
    assert "Cleaned durable memory" in (root / "pages" / "overview.md").read_text(
        encoding="utf-8"
    )


def test_agentic_lint_returns_partial_result_when_cognee_remember_fails(monkeypatch, tmp_path):
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    config = CodecompConfig(home=tmp_path / "home", redis=RedisSettings())
    registry = WikiRegistry(config)
    registry.create("opensource::codecomp", root=str(tmp_path))

    monkeypatch.setattr(agentic_lint, "RedisRawMemoryStore", FakeStore)
    monkeypatch.setattr(agentic_lint, "OpenAI", FakeOpenAI)
    monkeypatch.setattr(
        agentic_lint,
        "_ask_cognee",
        lambda query, dataset, top_k: ("Clean duplicates.", "ok", None),
    )
    monkeypatch.setattr(
        agentic_lint,
        "_remember_lint_cleanup",
        lambda config, wiki_ref, dataset, actions: (_ for _ in ()).throw(
            PermissionError("skill root denied")
        ),
    )

    result = agentic_lint.agentic_lint_wiki(
        config,
        "opensource::codecomp",
        max_iterations=1,
    )

    assert result.cognee_status == "remember_failed"
    assert result.cognee_error == "skill root denied"
    assert result.applied
