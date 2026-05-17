"""Machine-readable CLI for coding agents.

`codecomp` is for humans and configuration. `codecomp-tool` is for agents and
should keep stable JSON output.
"""

from __future__ import annotations

import argparse
import contextlib
import io
import json
import sys
from pathlib import Path
from typing import Any

from codecomp.config import load_config
from codecomp.tool.handlers import TOOLS, handle_tool_call


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    config = load_config()

    try:
        if args.command == "tools":
            return _print({"tools": TOOLS})

        if args.command == "active-wikis":
            return _print(handle_tool_call(config, "active_wikis", {"cwd": args.cwd or str(Path.cwd())}))

        if args.command == "search-wiki":
            return _print(
                handle_tool_call(
                    config,
                    "search_wiki",
                    {"query": args.query, "wiki": args.wiki, "cwd": args.cwd or str(Path.cwd())},
                )
            )

        if args.command == "search-raw":
            return _print(
                handle_tool_call(
                    config,
                    "search_raw",
                    {
                        "query": args.query,
                        "wiki": args.wiki,
                        "provider": args.provider,
                        "limit": args.limit,
                    },
                )
            )

        if args.command == "get-memory":
            return _print(handle_tool_call(config, "get_memory", {"id": args.id}))

        if args.command == "stats":
            return _print(handle_tool_call(config, "stats", {"cwd": args.cwd or str(Path.cwd())}))

        if args.command == "recent":
            return _print(
                handle_tool_call(
                    config,
                    "recent",
                    {"wiki": args.wiki, "limit": args.limit},
                )
            )

        if args.command == "ask":
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                result = handle_tool_call(
                    config,
                    "ask",
                    {
                        "query": args.query,
                        "wiki": args.wiki,
                        "cwd": args.cwd or str(Path.cwd()),
                        "top_k": args.top_k,
                        "verbose": args.verbose,
                    },
                )
            return _print(result)

        if args.command == "call":
            payload = json.loads(sys.stdin.read() or "{}")
            result = handle_tool_call(config, payload["name"], payload.get("arguments") or {})
            return _print(result)
    except Exception as exc:
        return _print({"error": str(exc)}, ok=False)

    parser.print_help()
    return 1


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="codecomp-tool")
    subcommands = parser.add_subparsers(dest="command")

    subcommands.add_parser("tools", help="List available agent tools")

    active = subcommands.add_parser("active-wikis", help="Return active wiki refs for a cwd")
    active.add_argument("--cwd")

    wiki = subcommands.add_parser("search-wiki", help="Search active wiki markdown")
    wiki.add_argument("query")
    wiki.add_argument("--wiki")
    wiki.add_argument("--cwd")

    raw = subcommands.add_parser("search-raw", help="Search normalized raw memories")
    raw.add_argument("query")
    raw.add_argument("--wiki")
    raw.add_argument("--provider")
    raw.add_argument("--limit", type=int, default=10)

    get = subcommands.add_parser("get-memory", help="Fetch a raw memory by id")
    get.add_argument("id")

    stats = subcommands.add_parser("stats", help="Return memory stats and active wikis")
    stats.add_argument("--cwd")

    recent = subcommands.add_parser("recent", help="Return recent raw memories")
    recent.add_argument("--wiki")
    recent.add_argument("--limit", type=int, default=10)

    ask = subcommands.add_parser("ask", help="Ask a question using Cognee retrieval first")
    ask.add_argument("query")
    ask.add_argument("--wiki")
    ask.add_argument("--cwd")
    ask.add_argument("--top-k", type=int, default=5)
    ask.add_argument("--verbose", action="store_true", help="Return full wiki/raw evidence")

    subcommands.add_parser("call", help="Read a JSON tool call from stdin")
    return parser


def _print(result: Any, *, ok: bool = True) -> int:
    print(json.dumps({"ok": ok, "result": result} if ok else {"ok": False, **result}, indent=2, default=str))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
