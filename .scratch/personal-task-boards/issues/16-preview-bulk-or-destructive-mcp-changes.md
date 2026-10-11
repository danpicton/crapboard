# 16: Preview bulk or destructive MCP changes

**What to build:** Before Codex makes bulk or destructive changes, the owner can review a concrete preview and authorize a separate confirmed commit. This includes archive operations performed through MCP.

**Blocked by:** 08: Archive tasks; 09: Archive boards; 15: Change one item through MCP.

**Status:** ready-for-agent

- [x] MCP can produce a preview showing each affected board or task and the proposed result without changing Markdown records.
- [x] A separate confirmed commit applies the previewed changes; without confirmation, no records change.
- [x] If a relevant record changes after preview, commit rejects the stale preview instead of applying a different result.
- [x] Bulk changes apply atomically or leave all records unchanged on failure, and MCP contract tests cover preview, confirmation, stale preview, and failed commit.

## Comments

- Implemented on `integration/personal-task-boards`. Verified preview shows proposed records and board archive effects without changing Markdown; commit requires separate confirmation; stale previews reject; and an injected write failure rolls records back. `python3 tools/style.py lint` and `python3 -m unittest discover -s tests -q` pass (44 tests).
