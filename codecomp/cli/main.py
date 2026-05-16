"""Codecomp CLI."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from codecomp.config import load_config
from codecomp.lint import lint_wiki
from codecomp.server import run_once
from codecomp.storage import RedisRawMemoryStore
from codecomp.wiki import WikiRegistry
from codecomp.wiki.search import search_wiki_files


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    config = load_config()

    if args.command == "init":
        config.ensure_dirs()
        record = WikiRegistry(config).init()
        print(f"Initialized Codecomp at {config.home}")
        print(f"Created wiki: {record.ref}")
        print(f"Redis URL: {config.redis.url}")
        return 0

    if args.command == "wiki":
        registry = WikiRegistry(config)
        if args.wiki_command == "create":
            record = registry.create(args.ref, root=args.root, description=args.description or "")
            print(json.dumps(record.__dict__, indent=2))
            return 0
        if args.wiki_command == "active":
            cwd = args.cwd or str(Path.cwd())
            print(json.dumps([record.__dict__ for record in registry.active_for_cwd(cwd)], indent=2))
            return 0
        if args.wiki_command == "list":
            print(json.dumps([record.__dict__ for record in registry.list()], indent=2))
            return 0

    if args.command == "ingest":
        count = run_once(
            config,
            provider=args.provider,
            root=Path(args.root).expanduser() if args.root else None,
            cwd=args.cwd or str(Path.cwd()),
            limit=args.limit,
        )
        print(f"Ingested {count} normalized memories into Redis")
        return 0

    if args.command == "search":
        if args.search_command == "raw":
            store = RedisRawMemoryStore(config.redis)
            results = store.search(args.query, wiki=args.wiki, provider=args.provider, limit=args.limit)
            print(json.dumps([memory.to_dict() for memory in results], indent=2))
            return 0
        if args.search_command == "wiki":
            registry = WikiRegistry(config)
            active = [record.ref for record in registry.active_for_cwd(args.cwd or str(Path.cwd()))]
            wikis = [args.wiki] if args.wiki else active
            results = search_wiki_files(config, args.query, wikis=wikis, limit=args.limit)
            print(json.dumps([result.__dict__ for result in results], indent=2))
            return 0

    if args.command == "lint":
        registry = WikiRegistry(config)
        if args.wiki:
            wiki_refs = [args.wiki]
        else:
            wiki_refs = [record.ref for record in registry.active_for_cwd(args.cwd or str(Path.cwd()))]
        proposals = []
        for wiki_ref in wiki_refs:
            proposals.extend(proposal.to_dict() for proposal in lint_wiki(config, wiki_ref))
        print(json.dumps(proposals, indent=2))
        return 0

    if args.command == "serve":
        count = run_once(
            config,
            provider=args.provider,
            root=Path(args.root).expanduser() if args.root else None,
            cwd=args.cwd or str(Path.cwd()),
            limit=args.limit,
        )
        print(f"Server one-shot complete: ingested {count} memories")
        return 0

    parser.print_help()
    return 1


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="codecomp")
    subcommands = parser.add_subparsers(dest="command")

    subcommands.add_parser("init", help="Initialize ~/.codecomp and the super:: wiki")

    wiki = subcommands.add_parser("wiki", help="Manage wiki registry")
    wiki_subcommands = wiki.add_subparsers(dest="wiki_command", required=True)
    wiki_create = wiki_subcommands.add_parser("create", help="Create or update a wiki")
    wiki_create.add_argument("ref", help="Wiki ref, e.g. coding::codecomp")
    wiki_create.add_argument("--root", help="Filesystem root that activates this wiki")
    wiki_create.add_argument("--description", help="Human-readable wiki description")
    wiki_active = wiki_subcommands.add_parser("active", help="Show active wikis for a cwd")
    wiki_active.add_argument("--cwd")
    wiki_subcommands.add_parser("list", help="List registered wikis")

    ingest = subcommands.add_parser("ingest", help="Scan provider history into Redis")
    ingest.add_argument("--provider", required=True, choices=["claude", "codex", "cursor", "opencode"])
    ingest.add_argument("--root", help="Override provider source root")
    ingest.add_argument("--cwd", help="CWD used to resolve active wikis")
    ingest.add_argument("--limit", type=int, help="Maximum normalized events to ingest")

    search = subcommands.add_parser("search", help="Search raw memories or wiki markdown")
    search_subcommands = search.add_subparsers(dest="search_command", required=True)
    raw = search_subcommands.add_parser("raw", help="Search normalized raw memories in Redis")
    raw.add_argument("query")
    raw.add_argument("--wiki")
    raw.add_argument("--provider")
    raw.add_argument("--limit", type=int, default=10)
    wiki_search = search_subcommands.add_parser("wiki", help="Search active wiki markdown")
    wiki_search.add_argument("query")
    wiki_search.add_argument("--wiki")
    wiki_search.add_argument("--cwd")
    wiki_search.add_argument("--limit", type=int, default=10)

    lint = subcommands.add_parser("lint", help="Lint active wiki markdown")
    lint.add_argument("--wiki")
    lint.add_argument("--cwd")

    serve = subcommands.add_parser("serve", help="Run server orchestration")
    serve.add_argument("--provider", default="claude", choices=["claude", "codex", "cursor", "opencode"])
    serve.add_argument("--root", help="Override provider source root")
    serve.add_argument("--cwd", help="CWD used to resolve active wikis")
    serve.add_argument("--limit", type=int, help="Maximum normalized events to ingest")

    return parser


if __name__ == "__main__":
    raise SystemExit(main())
