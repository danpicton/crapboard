# 08: Serve MCP over HTTP with agent tokens

**What to build:** Let agents on other hosts and containers use crapboard's MCP tools over the private network.

**Blocked by:** None.

**Status:** needs-triage

MCP is stdio only, so an agent must start the server itself on a machine with direct access to the data directory. Personal assistant agents in other containers and coding agents on other machines would need `docker exec` or SSH. ADR 0002 and the network-access spec deliberately excluded remote MCP, so this needs a new decision and ADR.

Decisions needed:

- Transport: MCP Streamable HTTP served by the existing web process, or a separate listener and port.
- Credentials: a separate bearer token for each agent, from a secret file or directory, so tokens can be revoked one at a time and writes are attributed (see 07).
- Permissions: whether some tokens are read-only, or limited to certain boards.
- Whether to keep stdio as it is for local use (suggested: yes).

- [ ] An ADR records the transport, credential, and permission decisions.
- [ ] Remote MCP requests without a valid token are rejected; tokens never appear in logs or responses.
- [ ] The same tool set and conflict behaviour as stdio, sharing the service lock with the browser.
- [ ] README documents configuration for a Codex or Claude Code client and for a container agent.
- [ ] Tests cover authorised and unauthorised calls, revocation, and a conflict between a remote MCP write and a browser write.

## Comments
