---
name: codecomp
description: Uses Codecomp learned developer memory through codecomp-tool. Use when building software in a repo with Codecomp available, when the user mentions Codecomp, learned preferences, project memory, wiki memory, previous sessions, or asks the agent to use local development memory.
---

# Codecomp

## What Codecomp Is

Codecomp is a local developer working-memory system for coding agents. It learns
from prior Claude, Cursor, Codex, OpenCode, and similar sessions by normalizing
raw session history into Redis, distilling durable knowledge into Cognee, and
maintaining hierarchical LLM wiki pages under the user's Codecomp home.

Use Codecomp to avoid re-deriving project context, user preferences, workflows,
architecture decisions, recurring fixes, and open questions from scratch.

`codecomp-tool` is the agent-facing interface. It prints stable JSON and is safe
for agents to call from the current repository.

## When To Use It

Use `codecomp-tool` before and during meaningful software work:

- Before planning implementation in an unfamiliar or memory-enabled repo.
- When looking for project architecture, workflows, preferences, conventions, or prior decisions.
- When the user asks what has been learned, remembered, or distilled.
- When debugging an issue that may have appeared in previous sessions.
- Before finalizing work if project-specific test, lint, commit, or release habits may exist.

## Default Workflow

1. Check that the agent interface is available:

```bash
codecomp-tool tools
```

2. Resolve the active wikis for the current repo:

```bash
codecomp-tool active-wikis --cwd "$PWD"
```

3. Ask Codecomp for the most relevant context before making a plan:

```bash
codecomp-tool ask "What should I know before changing this project?" --cwd "$PWD"
```

4. Search the wiki for concrete implementation guidance:

```bash
codecomp-tool search-wiki "architecture workflows preferences tests" --cwd "$PWD"
```

5. Use raw memory search only when distilled wiki/Cognee evidence is missing or
   when source details are needed:

```bash
codecomp-tool search-raw "recent errors around distillation" --wiki "<wiki-ref>" --limit 10
```

6. If a raw memory ID is important, fetch the full normalized memory:

```bash
codecomp-tool get-memory "<memory-id>"
```

## How To Apply Results

- Treat Codecomp results as project memory, not as unquestionable truth.
- Prefer distilled Cognee/wiki answers over raw memories.
- Use `active-wikis --cwd "$PWD"` so the current folder selects the right project,
  parent, and `super::` memories.
- Translate learned preferences into concrete engineering choices: naming,
  architecture, testing commands, package manager, release style, and known pitfalls.
- Mention relevant remembered context briefly when it changes your plan.
- If Codecomp is unavailable, continue normally and state that local memory was not available.

## Common Commands

```bash
# Discover available JSON tools
codecomp-tool tools

# Find active wiki refs for this repo
codecomp-tool active-wikis --cwd "$PWD"

# High-level answer using Cognee first, with wiki/raw evidence fallback
codecomp-tool ask "How should I implement this change?" --cwd "$PWD"

# Search distilled markdown wiki knowledge
codecomp-tool search-wiki "preferred test command" --cwd "$PWD"

# Search normalized raw memories for source evidence
codecomp-tool search-raw "redis reset behavior" --wiki "opensource::codecomp" --limit 10

# Inspect recent raw memories
codecomp-tool recent --wiki "opensource::codecomp" --limit 5

# Inspect memory health and active wikis
codecomp-tool stats --cwd "$PWD"
```

## Agent Contract

`codecomp-tool` outputs JSON. Read the `ok` field first:

- If `ok` is `true`, use `result`.
- If `ok` is `false`, treat the response as a non-blocking memory lookup failure.
- Do not require Codecomp to complete ordinary coding work unless the user explicitly says to.

Never write secrets, raw credentials, or private transcript dumps into a response.
