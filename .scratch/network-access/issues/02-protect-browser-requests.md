# 02: Protect browser requests

**What to build:** Apply host and origin validation, secure cookie settings, and CSRF checks to the authenticated browser interface, including the sign-in flow.

**Blocked by:** 01.

**Status:** ready-for-agent

- [x] Only configured HTTPS hostnames are served in network mode.
- [x] Cookies are host-only, Secure, HttpOnly, and SameSite; secrets are absent from URLs, HTML, and logs.
- [x] Cross-origin and CSRF attempts cannot mutate data or establish a session.
- [x] Tests cover allowed and rejected origins, missing and invalid CSRF tokens, and cookie scope.

## Comments

- Added host and form-request checks at the web boundary, secure cookies, and response security headers.
