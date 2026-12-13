# 05: Log requests and sign-in failures

**What to build:** Give the owner enough logs to run the service on a home server.

**Blocked by:** None.

**Status:** ready-for-agent

`log_message` in `crapboard/web.py` discards all output, so there is no record of requests, errors, or failed sign-ins. Unhandled exceptions only reach stderr through the default socketserver traceback.

- [ ] Each browser request logs method, path, status, and duration to stderr in a single line.
- [ ] Failed and throttled sign-ins are logged with the client address and host; the passphrase, session tokens, CSRF tokens, and cookies are never logged.
- [ ] Unhandled exceptions are logged and return a 500 page instead of dropping the connection.
- [ ] The MCP server logs tool errors to stderr only, never stdout.
- [ ] Tests confirm that secrets and tokens do not appear in log output.

## Comments
