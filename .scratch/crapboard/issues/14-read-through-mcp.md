# 14: Read through MCP

**What to build:** Codex can ask the local service for boards, tasks, unmet prerequisites, unfinished board work, and ranked What next suggestions through MCP.

**Blocked by:** 10: Show What next; 11: Review unfinished board work; 12: Recognize direct Markdown edits.

**Status:** ready-for-agent

- [x] MCP read capabilities expose board and task details, blocker explanations, board review, and What next results from the same records used by the web interface.
- [x] Read results respect archived items and the shared actionable-task and ranking rules.
- [x] External Markdown edits and validation errors have the same visible effect through MCP as through web-backed public operations.
- [x] Thin MCP contract tests verify the exposed capabilities and their results without duplicating private rule tests.

## Comments

- Implemented on `integration/personal-task-boards`. Verified MCP stdio handshake and read tools for active/archived records, blockers, board review, and ranked What next; direct Markdown edits and invalid-file errors match the shared service. `python3 tools/style.py format`, `python3 tools/style.py lint`, and `python3 -m unittest discover -s tests -q` pass (40 tests). README documents Codex configuration.
