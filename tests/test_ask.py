import codecomp.ask as ask_module
from codecomp.config import CodecompConfig, RedisSettings
from codecomp.models import NormalizedMemory, SourceRef
from codecomp.tool.handlers import handle_tool_call
from codecomp.wiki.files import ensure_wiki_files, wiki_path

from tests.test_redis_store import FakeRedis


class FakeStore:
    def __init__(self, _settings):
        self.memory = NormalizedMemory.create(
            source=SourceRef(provider="cursor", path="/tmp/session.jsonl", offset=0),
            kind="assistant_message",
            content="Distillation promotes Redis memories into Cognee.",
            wiki_refs=["opensource::codecomp"],
        )

    def search(self, query, *, wiki=None, provider=None, limit=10):
        return [self.memory]


def test_ask_wiki_uses_cognee_and_includes_fallback_evidence(monkeypatch, tmp_path):
    config = CodecompConfig(home=tmp_path / "home", redis=RedisSettings())
    ensure_wiki_files(config.wikis_dir, "opensource::codecomp")
    root = wiki_path(config.wikis_dir, "opensource::codecomp")
    (root / "pages" / "overview.md").write_text(
        "Distillation writes durable wiki knowledge.",
        encoding="utf-8",
    )

    monkeypatch.setattr(ask_module, "prepare_cognee_environment", lambda config, model: None)
    monkeypatch.setattr(
        ask_module,
        "_ask_cognee",
        lambda query, dataset, top_k: ("Cognee answer", "ok", None),
    )
    monkeypatch.setattr(ask_module, "RedisRawMemoryStore", lambda settings: FakeStore(settings))

    result = ask_module.ask_wiki(
        config,
        query="how does distill work",
        wiki_ref="opensource::codecomp",
    )

    assert result.dataset == "codecomp::opensource::codecomp"
    assert result.answer == "Cognee answer"
    assert result.cognee_status == "ok"
    assert result.wiki_hits
    assert result.raw_hits


def test_tool_ask_returns_compact_results_by_default(monkeypatch, tmp_path):
    config = CodecompConfig(home=tmp_path / "home", redis=RedisSettings())
    registry_path = config.registry_path
    registry_path.parent.mkdir(parents=True, exist_ok=True)
    registry_path.write_text(
        '{"wikis":[{"ref":"opensource::codecomp","roots":[],"description":""}]}',
        encoding="utf-8",
    )

    fake_result = ask_module.AskResult(
        query="q",
        wiki="opensource::codecomp",
        dataset="codecomp::opensource::codecomp",
        answer="a",
        cognee_status="ok",
        cognee_error=None,
        wiki_hits=[],
        raw_hits=[],
    )
    monkeypatch.setattr(
        "codecomp.tool.handlers.ask_wiki",
        lambda config, **kwargs: fake_result,
    )

    result = handle_tool_call(config, "ask", {"query": "q", "wiki": "opensource::codecomp"})

    assert result == [
        {
            "query": "q",
            "wiki": "opensource::codecomp",
            "answer": "a",
            "cognee_status": "ok",
            "cognee_error": None,
            "wiki_hit_count": 0,
            "raw_hit_count": 0,
        }
    ]


def test_tool_ask_can_return_verbose_evidence(monkeypatch, tmp_path):
    config = CodecompConfig(home=tmp_path / "home", redis=RedisSettings())
    registry_path = config.registry_path
    registry_path.parent.mkdir(parents=True, exist_ok=True)
    registry_path.write_text(
        '{"wikis":[{"ref":"opensource::codecomp","roots":[],"description":""}]}',
        encoding="utf-8",
    )

    fake_result = ask_module.AskResult(
        query="q",
        wiki="opensource::codecomp",
        dataset="codecomp::opensource::codecomp",
        answer="a",
        cognee_status="ok",
        cognee_error=None,
        wiki_hits=[{"path": "pages/overview.md"}],
        raw_hits=[{"id": "memory-1"}],
    )
    monkeypatch.setattr(
        "codecomp.tool.handlers.ask_wiki",
        lambda config, **kwargs: fake_result,
    )

    result = handle_tool_call(
        config,
        "ask",
        {"query": "q", "wiki": "opensource::codecomp", "verbose": True},
    )

    assert result == [fake_result.__dict__]


def test_answer_text_extracts_cognee_search_results():
    assert ask_module.answer_text(
        [{"search_result": ["First answer.", "Second answer."]}]
    ) == "First answer.\n\nSecond answer."
