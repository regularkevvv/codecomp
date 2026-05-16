import os
import sys
import types

from codecomp.config import CodecompConfig, RedisSettings
from codecomp.distill.cognee_adapter import CogneeDistiller, prepare_cognee_environment
from codecomp.models import NormalizedMemory, SourceRef
from codecomp.wiki.writer import WikiWrite


def test_prepare_environment_bridges_openai_key_to_cognee_env(monkeypatch, tmp_path):
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    for name in (
        "LLM_API_KEY",
        "EMBEDDING_API_KEY",
        "BAML_LLM_API_KEY",
        "DATA_ROOT_DIRECTORY",
        "SYSTEM_ROOT_DIRECTORY",
        "CACHE_ROOT_DIRECTORY",
        "COGNEE_LOGS_DIR",
    ):
        monkeypatch.delenv(name, raising=False)

    config = CodecompConfig(home=tmp_path / "home", redis=RedisSettings())
    distiller = CogneeDistiller(
        config=config,
        wiki_ref="opensource::codecomp",
        skills_root=tmp_path / "skills",
        model="gpt-4.1-mini",
    )

    prepare_cognee_environment(config, model=distiller.model)

    assert distiller.dataset == "codecomp::opensource::codecomp"
    assert os.environ["LLM_API_KEY"] == "test-key"
    assert os.environ["EMBEDDING_API_KEY"] == "test-key"
    assert os.environ["BAML_LLM_API_KEY"] == "test-key"
    assert os.environ["LLM_MODEL"] == "openai/gpt-4.1-mini"
    assert os.environ["BAML_LLM_MODEL"] == "gpt-4.1-mini"
    assert (tmp_path / "home" / "cognee" / "system").exists()


def test_prepare_environment_loads_llm_key_from_project_env(monkeypatch, tmp_path):
    for name in (
        "OPENAI_API_KEY",
        "LLM_API_KEY",
        "EMBEDDING_API_KEY",
        "BAML_LLM_API_KEY",
    ):
        monkeypatch.delenv(name, raising=False)
    project = tmp_path / "project"
    project.mkdir()
    (project / ".env").write_text("LLM_API_KEY=env-llm-key\n", encoding="utf-8")
    monkeypatch.chdir(project)

    config = CodecompConfig(home=tmp_path / "home", redis=RedisSettings())

    prepare_cognee_environment(config, model="gpt-4.1-mini")

    assert os.environ["OPENAI_API_KEY"] == "env-llm-key"
    assert os.environ["LLM_API_KEY"] == "env-llm-key"
    assert os.environ["EMBEDDING_API_KEY"] == "env-llm-key"
    assert os.environ["BAML_LLM_API_KEY"] == "env-llm-key"


def test_prepare_environment_loads_openai_key_from_codecomp_home_env(monkeypatch, tmp_path):
    for name in (
        "OPENAI_API_KEY",
        "LLM_API_KEY",
        "EMBEDDING_API_KEY",
        "BAML_LLM_API_KEY",
    ):
        monkeypatch.delenv(name, raising=False)
    config = CodecompConfig(home=tmp_path / "home", redis=RedisSettings())
    config.home.mkdir(parents=True)
    (config.home / ".env").write_text("OPENAI_API_KEY=home-openai-key\n", encoding="utf-8")
    empty_cwd = tmp_path / "empty"
    empty_cwd.mkdir()
    monkeypatch.chdir(empty_cwd)

    prepare_cognee_environment(config, model="gpt-4.1-mini")

    assert os.environ["OPENAI_API_KEY"] == "home-openai-key"
    assert os.environ["LLM_API_KEY"] == "home-openai-key"


def test_prepare_environment_allows_packaged_skill_roots(monkeypatch, tmp_path):
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    monkeypatch.delenv("COGNEE_SKILL_SOURCE_ROOTS", raising=False)
    config = CodecompConfig(home=tmp_path / "home", redis=RedisSettings())

    prepare_cognee_environment(config, model="gpt-4.1-mini")

    roots = os.environ["COGNEE_SKILL_SOURCE_ROOTS"].split(os.pathsep)
    assert any(root.endswith("codecomp/skills") for root in roots)


def test_cognee_remember_runs_per_written_wiki_dataset(monkeypatch, tmp_path):
    calls = []

    async def fake_remember(content, dataset_name=None, content_type=None):
        calls.append(
            {
                "content": content,
                "dataset_name": dataset_name,
                "content_type": content_type,
            }
        )

    monkeypatch.setitem(sys.modules, "cognee", types.SimpleNamespace(remember=fake_remember))
    skills_root = tmp_path / "skills"
    skills_root.mkdir()
    config = CodecompConfig(home=tmp_path / "home", redis=RedisSettings())
    distiller = CogneeDistiller(
        config=config,
        wiki_ref="opensource::codecomp",
        target_wikis=["super::", "opensource", "opensource::codecomp"],
        skills_root=skills_root,
        model="gpt-4.1-mini",
    )
    memory = NormalizedMemory.create(
        source=SourceRef(provider="cursor", path="/tmp/session.jsonl", offset=0),
        kind="user_message",
        content="remember uv workflows",
    )
    writes = [
        WikiWrite(
            wiki_ref="opensource::codecomp",
            page_path="pages/workflows.md",
            operation="append",
            markdown="- Use uv.",
            source_memory_ids=[memory.id],
            reason="Project workflow.",
        ),
        WikiWrite(
            wiki_ref="super::",
            page_path="pages/recent-focus.md",
            operation="append",
            markdown="- Working on Codecomp.",
            source_memory_ids=[memory.id],
            reason="Current focus.",
        ),
    ]

    status, error = distiller._remember_in_cognee(writes, [memory])

    assert status == "remembered"
    assert error is None
    datasets = {call["dataset_name"] for call in calls}
    assert datasets == {"codecomp::opensource::codecomp", "codecomp::super::"}
