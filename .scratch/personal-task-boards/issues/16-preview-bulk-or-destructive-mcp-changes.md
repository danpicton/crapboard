# 16: Preview bulk or destructive MCP changes

**What to build:** Before Codex makes bulk or destructive changes, the owner can review a concrete preview and authorize a separate confirmed commit. This includes archive operations performed through MCP.

**Blocked by:** 08: Archive tasks; 09: Archive boards; 15: Change one item through MCP.

**Status:** ready-for-agent

- [ ] MCP can produce a preview showing each affected board or task and the proposed result without changing Markdown records.
- [ ] A separate confirmed commit applies the previewed changes; without confirmation, no records change.
- [ ] If a relevant record changes after preview, commit rejects the stale preview instead of applying a different result.
- [ ] Bulk changes apply atomically or leave all records unchanged on failure, and MCP contract tests cover preview, confirmation, stale preview, and failed commit.
