# 06: Add timeouts, preview clean-up, and a health check

**What to build:** Small operability fixes for a long-running service.

**Blocked by:** None.

**Status:** ready-for-agent

- The request handler has no socket timeout, so a slow or idle client holds a thread indefinitely.
- `preview_changes` writes `.previews/<id>.json` files that remain forever unless committed.
- There is no health endpoint, and every unauthenticated path redirects or returns 421, so a container health check has nothing simple to call.

- [ ] The browser handler sets a request timeout (for example 30 seconds).
- [ ] Previews older than a fixed age (for example 24 hours) are removed when a new preview is created or committed, and committing an expired preview returns a clear error.
- [ ] A `/healthz` endpoint returns 200 without authentication or a configured `Host`, reveals no board data, and fails when the data directory is unusable.
- [ ] The Dockerfile declares a `HEALTHCHECK` that calls `/healthz`.
- [ ] Tests cover the timeout setting, preview expiry, and the health endpoint in both local and authenticated modes.

## Comments
