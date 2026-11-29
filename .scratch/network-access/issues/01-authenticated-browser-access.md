# 01: Authenticate private-network browser access

**What to build:** Add secret-file configuration, two allowed HTTPS origins, shared passphrase sign-in, persistent fixed-lifetime sessions, sign-out, rotation invalidation, and failed sign-in throttling at the web boundary.

**Blocked by:** None.

**Status:** ready-for-agent

- [x] A non-loopback listener refuses to start without valid auth and origin settings; loopback development still works.
- [x] Every protected GET and POST requires a valid session, with separate host-only cookies for the two origins.
- [x] Sessions last 30 days, survive ordinary restarts, and are revoked by sign-out or passphrase replacement plus restart.
- [x] Failed sign-ins slow down without permanent lockout.
- [x] Browser tests cover authorized and unauthorized requests, both hosts, expiry, restart, rotation, and sign-out.

## Comments

- Implemented with a shared passphrase file, persistent token store, and browser sign-in flow. Verified with `tests/test_auth.py`.
- Reviewed the sign-in failure path so an incorrect passphrase or temporary throttle still shows the form, and normalized configured hostnames. Final check: 9 focused auth tests, 63 total tests, and style lint pass.
