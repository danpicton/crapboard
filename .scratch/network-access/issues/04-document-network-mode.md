# 04: Document network mode

**What to build:** Document deployment-neutral configuration and the browser experience.

**Blocked by:** 01, 02, 03.

**Status:** ready-for-agent

- [x] README covers secret-file setup and rotation, allowed HTTPS origins, network binding, session behavior, and local MCP.
- [x] README makes clear that server, TLS, gateway, and orchestration setup are supplied separately.
- [x] Lint and service, browser, and MCP tests pass.

## Comments

- Verified with `UV_CACHE_DIR=/tmp/crapboard-uv-cache uv run python -m unittest discover -s tests -q` (61 tests) and `UV_CACHE_DIR=/tmp/crapboard-uv-cache uv run python tools/style.py lint`.
