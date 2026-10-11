# 14: Read through MCP

**What to build:** Codex can ask the local service for boards, tasks, unmet prerequisites, unfinished board work, and ranked What next suggestions through MCP.

**Blocked by:** 10: Show What next; 11: Review unfinished board work; 12: Recognize direct Markdown edits.

**Status:** ready-for-agent

- [ ] MCP read capabilities expose board and task details, blocker explanations, board review, and What next results from the same records used by the web interface.
- [ ] Read results respect archived items and the shared actionable-task and ranking rules.
- [ ] External Markdown edits and validation errors have the same visible effect through MCP as through web-backed public operations.
- [ ] Thin MCP contract tests verify the exposed capabilities and their results without duplicating private rule tests.
