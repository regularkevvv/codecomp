import os

from codecomp.config import CodecompConfig, RedisSettings
from codecomp.distill.cognee_adapter import CogneeDistiller, prepare_cognee_environment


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
