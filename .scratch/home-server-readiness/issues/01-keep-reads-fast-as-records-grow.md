# 01: Keep reads fast as records grow

**What to build:** Remove the per-call and nested-loop costs that make browser pages and `what_next` slow with a few hundred tasks.

**Blocked by:** None.

**Status:** ready-for-agent

Causes found in the audit:

- `_refresh_index` (`crapboard/service.py`) reads and SHA-256 hashes every Markdown file on every `_get` and `_list`, so one page render that calls the service N times reads every file N times.
- `what_next` calls `_descendant_ids` inside a generator for every task, and `unmet_dependencies` per task, giving roughly cubic work per board.
- The task page (`crapboard/web.py`) calls `service.get_board` once per dependency option, and repeats `list_boards`/`list_tasks`.
- The MCP server builds a fresh `Crapboard` per tool call, which runs a full `rebuild_index`.

- [ ] Change detection uses a cheap signature (for example file name, size, and `mtime_ns`) and only hashes or reparses when that changes; direct Markdown edits are still detected.
- [ ] `what_next` and `board_review` compute the descendant map and task lookup once per board.
- [ ] The task page fetches boards and tasks once per request.
- [ ] The MCP server reuses one service instance across tool calls without missing direct edits or writes from the web process.
- [ ] A test or benchmark shows `what_next` and the task page staying well under one second with 1,000 tasks.
- [ ] Record versions remain content hashes, so conflict detection is unchanged.

## Comments
