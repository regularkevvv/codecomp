import json

from codecomp.ingest.normalizer import normalize_jsonl_file


def test_normalize_claude_message(tmp_path):
    source = tmp_path / "claude.jsonl"
    source.write_text(
        json.dumps(
            {
                "type": "user",
                "sessionId": "session-1",
                "timestamp": "2026-05-16T21:00:00Z",
                "cwd": "/repo/codecomp",
                "gitBranch": "develop",
                "version": "1.0.0",
                "message": {
                    "role": "user",
                    "content": [{"type": "text", "text": "Remember that tests use uv."}],
                },
            }
        )
        + "\n",
        encoding="utf-8",
    )

    memories = list(normalize_jsonl_file(source, provider="claude", wiki_refs=["super::"]))

    assert len(memories) == 1
    memory = memories[0]
    assert memory.source.provider == "claude"
    assert memory.source.session_id == "session-1"
    assert memory.source.offset == 0
    assert memory.kind == "user_message"
    assert memory.content == "Remember that tests use uv."
    assert memory.timestamp == "2026-05-16T21:00:00Z"
    assert memory.context.cwd == "/repo/codecomp"
    assert memory.context.git_branch == "develop"
    assert memory.wiki_refs == ["super::"]


def test_normalize_codex_session_meta_and_turn(tmp_path):
    source = tmp_path / "codex.jsonl"
    source.write_text(
        "\n".join(
            [
                json.dumps(
                    {
                        "session_meta": {
                            "id": "codex-session-1",
                            "timestamp": "2026-05-16T21:01:00Z",
                            "cwd": "/repo/codecomp",
                            "cli_version": "0.1.0",
                        }
                    }
                ),
                json.dumps(
                    {
                        "timestamp": "2026-05-16T21:02:00Z",
                        "turn_context": {"cwd": "/repo/codecomp"},
                        "message": {"content": "Run the ingestion MVP next."},
                    }
                ),
            ]
        )
        + "\n",
        encoding="utf-8",
    )

    memories = list(normalize_jsonl_file(source, provider="codex", wiki_refs=["super::", "coding"]))

    assert len(memories) == 2
    assert memories[0].source.provider == "codex"
    assert memories[0].source.session_id == "codex-session-1"
    assert memories[0].source.offset == 0
    assert memories[0].kind == "metadata"
    assert memories[0].context.cwd == "/repo/codecomp"
    assert memories[1].source.offset == 1
    assert memories[1].kind == "event"
    assert memories[1].content == "Run the ingestion MVP next."
    assert memories[1].context.cwd == "/repo/codecomp"
    assert memories[1].wiki_refs == ["super::", "coding"]


def test_normalize_jsonl_respects_start_offset(tmp_path):
    source = tmp_path / "claude.jsonl"
    source.write_text(
        "\n".join(
            [
                json.dumps({"message": {"role": "user", "content": "old"}}),
                json.dumps({"message": {"role": "assistant", "content": "new"}}),
            ]
        )
        + "\n",
        encoding="utf-8",
    )

    memories = list(
        normalize_jsonl_file(source, provider="claude", wiki_refs=["super::"], start_offset=1)
    )

    assert len(memories) == 1
    assert memories[0].source.offset == 1
    assert memories[0].kind == "assistant_message"
    assert memories[0].content == "new"


def test_normalize_cursor_transcript_message(tmp_path):
    source_root = tmp_path / "projects" / "Users-example-dev-codecomp"
    source = source_root / "agent-transcripts" / "cursor-session-1" / "cursor-session-1.jsonl"
    source.parent.mkdir(parents=True)
    source.write_text(
        json.dumps(
            {
                "role": "assistant",
                "message": {
                    "content": [
                        {"type": "text", "text": "Cursor should remember this repo uses uv."}
                    ]
                },
            }
        )
        + "\n",
        encoding="utf-8",
    )

    memories = list(
        normalize_jsonl_file(source, provider="cursor", wiki_refs=["super::", "opensource::codecomp"])
    )

    assert len(memories) == 1
    assert memories[0].source.provider == "cursor"
    assert memories[0].source.session_id == "cursor-session-1"
    assert memories[0].kind == "assistant_message"
    assert memories[0].content == "Cursor should remember this repo uses uv."
    assert memories[0].wiki_refs == ["super::", "opensource::codecomp"]
    assert memories[0].context.cwd == "/Users/example/dev/codecomp"
    assert memories[0].metadata["cursor_project"] == "Users-example-dev-codecomp"
