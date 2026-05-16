import json

from codecomp.ingest.cursor import IngestionCursorStore
from codecomp.ingest.scanner import scan_provider


def test_scan_provider_uses_cursor_for_idempotent_jsonl_scans(tmp_path):
    root = tmp_path / "sessions"
    root.mkdir()
    source = root / "session.jsonl"
    source.write_text(
        "\n".join(
            [
                json.dumps({"message": {"role": "user", "content": "first"}}),
                json.dumps({"message": {"role": "assistant", "content": "second"}}),
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    cursor_store = IngestionCursorStore(tmp_path / "state" / "cursors.json")

    first_pass = list(
        scan_provider(
            "claude",
            root=root,
            wiki_refs=["super::"],
            limit=1,
            cursor_store=cursor_store,
        )
    )
    second_pass = list(
        scan_provider(
            "claude",
            root=root,
            wiki_refs=["super::"],
            cursor_store=cursor_store,
        )
    )
    third_pass = list(
        scan_provider(
            "claude",
            root=root,
            wiki_refs=["super::"],
            cursor_store=cursor_store,
        )
    )

    assert [memory.content for memory in first_pass] == ["first"]
    assert [memory.content for memory in second_pass] == ["second"]
    assert third_pass == []
    assert cursor_store.all()[0].next_offset == 2


def test_cursor_resets_when_file_is_truncated(tmp_path):
    source = tmp_path / "session.jsonl"
    source.write_text(
        json.dumps({"message": {"role": "user", "content": "before"}}) + "\n",
        encoding="utf-8",
    )
    cursor_store = IngestionCursorStore(tmp_path / "state" / "cursors.json")
    cursor_store.mark_processed("claude", source, next_offset=10)

    source.write_text(
        json.dumps({"message": {"role": "user", "content": "after"}}) + "\n",
        encoding="utf-8",
    )

    assert cursor_store.start_offset("claude", source) == 0
