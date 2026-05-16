from codecomp.config import CodecompConfig, RedisSettings
from codecomp.lint import lint_wiki
from codecomp.wiki.files import iter_wiki_markdown
from codecomp.wiki.registry import WikiRegistry


def test_active_wikis_include_super_parent_and_specific_ref(tmp_path):
    config = CodecompConfig(home=tmp_path / "home", redis=RedisSettings())
    project = tmp_path / "repo" / "codecomp"
    project.mkdir(parents=True)

    registry = WikiRegistry(config)
    registry.init()
    registry.create("coding::codecomp", root=str(project))

    active_refs = {record.ref for record in registry.active_for_cwd(str(project))}

    assert active_refs == {"super::", "coding", "coding::codecomp"}


def test_parent_wiki_markdown_iteration_excludes_child_wiki_pages(tmp_path):
    config = CodecompConfig(home=tmp_path / "home", redis=RedisSettings())
    registry = WikiRegistry(config)
    registry.init()
    registry.create("coding::codecomp", root=str(tmp_path))

    parent_paths = {
        str(path.relative_to(config.wikis_dir / "coding"))
        for path in iter_wiki_markdown(config.wikis_dir, "coding")
    }

    assert "what.md" in parent_paths
    assert "pages/overview.md" in parent_paths
    assert all(not path.startswith("codecomp/") for path in parent_paths)
    assert lint_wiki(config, "coding") == []
