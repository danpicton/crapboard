# Private network browser access

Status: ready-for-agent

## Problem Statement

crapboard's browser interface is currently safe to use only as a local, unauthenticated service. The owner wants to use the same instance from desktop and mobile through a home network and private meshnet, without tying the application to a deployment platform.

## Solution

Add application-owned browser authentication and safe concurrent writes. One shared passphrase grants full access. Two configured HTTPS subdomains reach the same instance and data directory. MCP stays local stdio. See [ADR 0002](../../docs/adr/0002-app-owned-shared-browser-authentication.md).

## User Stories

1. As the owner, I can supply a passphrase through a secret file and start a network listener without changing the deployment platform.
2. As a browser user, I sign in once per hostname and use boards and tasks on desktop or mobile for 30 days.
3. As a browser user, I can sign out on the current hostname.
4. As the owner, I can replace the passphrase file and restart to sign out every browser.
5. As the owner, I can use the browser and local MCP process concurrently without silently losing a record edit.

## Acceptance Criteria

- Network binding fails at startup without an authentication secret and two explicit allowed HTTPS origins. Unauthenticated loopback development remains available.
- All browser content and mutations on a network listener require a valid session, except the sign-in page and its submission. Invalid, expired, or revoked sessions are rejected.
- The passphrase is never put in a URL, page response, log, or persistent browser storage. Repeated failed sign-ins are slowed without a permanent lockout.
- Sessions use unpredictable tokens, persist across ordinary restarts, expire 30 days after sign-in without sliding renewal, and become invalid after passphrase replacement and restart. Sign out revokes the current session.
- Cookies are host-only, `Secure`, `HttpOnly`, and `SameSite`; a sign-in on one configured hostname does not sign in the other. The app accepts only the configured hostnames and rejects cross-origin form submissions. Mutating forms have CSRF protection.
- Existing HTML forms work on mobile. The browser does not need a JavaScript client or a new public API.
- Web, MCP, and direct Markdown edits retain conflict detection. Competing writes from separate processes cannot both pass a stale version check and overwrite one another silently. The Markdown files remain authoritative and the SQLite index remains rebuildable.
- Tests cover startup failures, both hosts, sign-in and sign-out, expiry, restart and rotation, rejection of unauthorized reads and writes, CSRF, throttling, and competing writes.
- README documents deployment-neutral settings, HTTPS origin requirements, secret-file rotation, and the unchanged local MCP workflow.

## Out of Scope

- Server, TLS, gateway, container, or orchestration setup.
- Public internet exposure, separate user accounts, permissions, per-device revocation, and single sign-on across subdomains.
- A remotely accessible MCP server, mobile app, or general-purpose JSON API.

## Relation to earlier spec

This extends `.scratch/crapboard/spec.md`. Its earlier exclusion of remote hosting described the first local release; this spec adds private-network browser access without changing the board and task domain model.
