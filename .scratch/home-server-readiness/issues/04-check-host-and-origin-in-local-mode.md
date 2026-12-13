# 04: Check Host and Origin in local mode

**What to build:** Protect the unauthenticated loopback listener against cross-site form posts and DNS rebinding.

**Blocked by:** None.

**Status:** ready-for-agent

Without `--auth-secret-file`, the handler accepts any `Host` header and any cross-origin POST. A website open in the owner's browser can post forms to `http://127.0.0.1:8000` (for example to create boards). With DNS rebinding it can also read pages and then submit edits with valid versions. The authenticated mode is not affected.

- [ ] In local mode, requests whose `Host` is not a loopback name or address for the listening port return 421.
- [ ] In local mode, POSTs with an `Origin` or `Referer` that does not match the request's own loopback origin return 403.
- [ ] Ordinary same-origin browser use and the existing tests keep working.
- [ ] Browser tests cover a foreign `Host`, a cross-origin POST, and a same-origin POST.

## Comments
