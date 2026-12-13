# 07: Record who changed what

**What to build:** An attributable history of changes made by the owner and by each agent.

**Blocked by:** None. Pairs with 08 if agents get individual tokens.

**Status:** needs-triage

Several agents and the browser will write to the same records, and there is no record of who made a change or what it replaced. Mistakes by an agent are hard to spot or undo.

Decision needed, options:

- **Git-backed data directory:** commit after each write with the actor in the message. Gives full history and easy rollback, and fits Markdown as the source of truth, but adds a Git dependency and a cost to every write.
- **Append-only change log:** a JSON Lines file in the data directory with timestamp, actor, action, record ID, and before and after versions. Simple and dependency-free, but rollback is manual.

Actor sources: `browser` for web sessions; the MCP `initialize` `clientInfo.name`, or the token name once issue 08 exists.

- [ ] Every create, update, archive, restore, move, and committed preview records the actor and the affected record IDs.
- [ ] Direct Markdown edits are distinguishable (for example recorded as `external` when detected).
- [ ] The owner can see recent changes for a task or board in the browser, and agents can read them through MCP.
- [ ] Tests cover attribution from the browser and MCP.

## Comments
