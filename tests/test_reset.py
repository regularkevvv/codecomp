from codecomp.config import CodecompConfig, RedisSettings
import codecomp.reset as reset_module


class FakeStore:
    def __init__(self, _settings):
        pass

    def delete_all(self):
        return 7


def test_reset_memory_removes_only_runtime_paths(monkeypatch, tmp_path):
    config = CodecompConfig(home=tmp_path / "home", redis=RedisSettings())
    config.ensure_dirs()
    cognee = config.home / "cognee"
    keep = config.home / ".env"
    for path in (config.wikis_dir, config.state_dir, cognee):
        path.mkdir(parents=True, exist_ok=True)
        (path / "file.txt").write_text("data", encoding="utf-8")
    keep.write_text("OPENAI_API_KEY=test", encoding="utf-8")

    monkeypatch.setattr(reset_module, "RedisRawMemoryStore", FakeStore)

    result = reset_module.reset_memory(config)

    assert result.removed_redis_keys == 7
    assert keep.exists()
    assert config.wikis_dir.exists()
    assert config.state_dir.exists()
    assert not cognee.exists()
