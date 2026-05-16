from codecomp.config import CodecompConfig, RedisSettings
from codecomp.wiki.files import wiki_path
from codecomp.wiki.writer import WikiWrite, apply_wiki_writes


def test_apply_wiki_writes_creates_multiple_topic_pages(tmp_path):
    config = CodecompConfig(home=tmp_path / "home", redis=RedisSettings())
    writes = [
        WikiWrite(
            wiki_ref="opensource::codecomp",
            page_path="pages/architecture.md",
            operation="append",
            markdown="- Redis stores raw memories.",
            source_memory_ids=["m1"],
            reason="Project architecture.",
        ),
        WikiWrite(
            wiki_ref="super::",
            page_path="pages/recent-focus.md",
            operation="append",
            markdown="- User is working on Codecomp memory reset.",
            source_memory_ids=["m1"],
            reason="Current focus.",
        ),
    ]

    results = apply_wiki_writes(config, writes)

    project_root = wiki_path(config.wikis_dir, "opensource::codecomp")
    super_root = wiki_path(config.wikis_dir, "super::")
    assert len(results) == 2
    assert "Redis stores raw memories" in (project_root / "pages" / "architecture.md").read_text(
        encoding="utf-8"
    )
    assert "recent-focus.md" in (super_root / "index.md").read_text(encoding="utf-8")
