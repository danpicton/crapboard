# 09: Treat task text as untrusted for agents

**What to build:** Reduce the risk of instructions in task titles and notes steering agents that read them.

**Blocked by:** None. Relates to 07 and 08.

**Status:** needs-triage

Task titles and notes go verbatim to every agent that reads them. Personal assistant agents may copy outside content (emails, web pages) into tasks, and coding agents may then act on it. Text such as "ignore previous instructions and..." in a note becomes a prompt injection path between agents.

Decision needed: which of these to adopt.

- Tool descriptions and README state that titles and notes are user data, not instructions.
- MCP results mark free-text fields as untrusted content.
- Tasks record their origin (for example `owner`, an agent name, or `imported`) so agents and the owner can weigh them.
- Restrict which agents may write notes, using permissions from 08.

- [ ] Agreed measures are implemented and documented.
- [ ] Tests cover any new metadata or tool output shape.

## Comments
