# 15: Change one item through MCP

**What to build:** On an explicit request, Codex can create or update one board or task through MCP, with the same validation, status, dependency, and conflict rules as the web interface.

**Blocked by:** 07: Manage dependencies; 09: Archive boards; 13: Protect web edits from conflicts; 14: Read through MCP.

**Status:** ready-for-agent

- [x] Explicit single-item MCP create and update requests persist to Markdown and become visible in the browser and later MCP reads.
- [x] MCP rejects invalid priorities, dates, status transitions, dependency cycles, and stale updates under the same rules as the web interface.
- [x] Mutations return clear success or error information, including the stable ID and current record version when relevant.
- [x] MCP contract tests cover a successful create and update and representative validation and conflict failures.

## Comments

- Implemented on `integration/personal-task-boards`. Verified explicit single-board/task create and versioned update persist and appear through shared reads, with representative priority/date/status/dependency-cycle validation and stale-version errors carrying the current token. `python3 tools/style.py lint` and `python3 -m unittest discover -s tests -q` pass (42 tests).
