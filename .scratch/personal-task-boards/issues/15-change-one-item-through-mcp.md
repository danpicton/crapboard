# 15: Change one item through MCP

**What to build:** On an explicit request, Codex can create or update one board or task through MCP, with the same validation, status, dependency, and conflict rules as the web interface.

**Blocked by:** 07: Manage dependencies; 09: Archive boards; 13: Protect web edits from conflicts; 14: Read through MCP.

**Status:** ready-for-agent

- [ ] Explicit single-item MCP create and update requests persist to Markdown and become visible in the browser and later MCP reads.
- [ ] MCP rejects invalid priorities, dates, status transitions, dependency cycles, and stale updates under the same rules as the web interface.
- [ ] Mutations return clear success or error information, including the stable ID and current record version when relevant.
- [ ] MCP contract tests cover a successful create and update and representative validation and conflict failures.
