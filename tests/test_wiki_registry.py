from codecomp.config import CodecompConfig, RedisSettings
from codecomp.lint import lint_wiki
from codecomp.wiki.files import WikiProfile, iter_wiki_markdown, wiki_path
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


def test_wiki_create_writes_rich_what_template_and_preferred_pages(tmp_path):
    config = CodecompConfig(home=tmp_path / "home", redis=RedisSettings())
    registry = WikiRegistry(config)
    registry.create(
        "opensource::codecomp",
        root=str(tmp_path),
        profile=WikiProfile(
            purpose="Explain Codecomp.",
            scope="This repo and its memory system.",
            include=["architecture", "workflows"],
            exclude=["private secrets"],
            preferred_pages=["pages/architecture.md", "workflows"],
        ),
    )

    root = wiki_path(config.wikis_dir, "opensource::codecomp")
    what = (root / "what.md").read_text(encoding="utf-8")

    assert "## Purpose" in what
    assert "Explain Codecomp." in what
    assert "- architecture" in what
    assert "- private secrets" in what
    assert "## Parent Promotion Rules" in what
    assert (root / "pages" / "architecture.md").exists()
    assert (root / "pages" / "workflows.md").exists()


def test_nested_wiki_lint_checks_owned_pages(tmp_path):
    config = CodecompConfig(home=tmp_path / "home", redis=RedisSettings())
    registry = WikiRegistry(config)
    registry.create("opensource::codecomp", root=str(tmp_path))
    root = wiki_path(config.wikis_dir, "opensource::codecomp")
    (root / "pages" / "empty.md").write_text("", encoding="utf-8")

    proposals = lint_wiki(config, "opensource::codecomp")

    assert any(
        proposal.type == "empty_page" and proposal.path == "pages/empty.md"
        for proposal in proposals
    )
