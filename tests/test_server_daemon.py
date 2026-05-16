import json

from codecomp.config import CodecompConfig, RedisSettings
from codecomp.server.daemon import _attach_active_wikis
from codecomp.models import ExecutionContext, NormalizedMemory, SourceRef
from codecomp.wiki import WikiRegistry


def test_attach_active_wikis_uses_memory_context_cwd(tmp_path):
    project = tmp_path / "opensource" / "codecomp"
    project.mkdir(parents=True)
    config = CodecompConfig(home=tmp_path / "home", redis=RedisSettings())
    registry = WikiRegistry(config)
    registry.init()
    registry.create("opensource::codecomp", root=str(project))
    memory = NormalizedMemory.create(
        source=SourceRef(provider="cursor", path="/tmp/session.jsonl", offset=0),
        kind="user_message",
        content="hello",
        context=ExecutionContext(cwd=str(project)),
        wiki_refs=["super::"],
    )

    mapped = _attach_active_wikis(memory, registry, fallback_cwd=None)

    assert mapped.wiki_refs == ["opensource", "opensource::codecomp", "super::"]


def test_attach_active_wikis_uses_fallback_cwd_only_when_memory_lacks_context(tmp_path):
    project = tmp_path / "opensource" / "codecomp"
    project.mkdir(parents=True)
    config = CodecompConfig(home=tmp_path / "home", redis=RedisSettings())
    registry = WikiRegistry(config)
    registry.init()
    registry.create("opensource::codecomp", root=str(project))
    memory = NormalizedMemory.create(
        source=SourceRef(provider="codex", path="/tmp/session.jsonl", offset=0),
        kind="event",
        content=json.dumps({"message": "no cwd"}),
        wiki_refs=["super::"],
    )

    mapped = _attach_active_wikis(memory, registry, fallback_cwd=str(project))

    assert mapped.wiki_refs == ["opensource", "opensource::codecomp", "super::"]
