---
description: Lint Codecomp wikis for duplicate, conflicting, stale, or uncovered knowledge.
allowed-tools: memory_search
---

# Instructions

Review wiki pages, index entries, Cognee graph context, and related raw memories.
Produce concrete cleanup actions for durable wiki memory. The raw Redis memories
remain source evidence; clean the distilled/wiki memory by updating, creating, or
appending markdown pages.

Check for:

- Duplicate claims that should be merged.
- Conflicting claims that need source-backed resolution.
- Stale claims that should be marked superseded.
- Raw memory clusters that are not represented in the wiki.
- Project-only facts that should not live in parent or `super::` wikis.
- Parent/super-worthy preferences or workflows trapped in project pages.

Return JSON cleanup actions with `wiki_ref`, `page_path`, `operation`,
`markdown`, `source_memory_ids`, and `reason`. Prefer `update` when cleaning an
existing page. Do not invent unsupported facts.
