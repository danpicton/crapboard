# 03: Allow long task notes in the browser

**What to build:** Let the browser save task notes of realistic length, and never lose typed text on a rejected save.

**Blocked by:** None.

**Status:** ready-for-agent

`do_POST` in `crapboard/web.py` rejects any body over 8,192 bytes with a 413 page. Form encoding expands text (each newline becomes `%0D%0A`, and each non-ASCII byte becomes three characters), so a few kilobytes of notes are enough to hit the limit, and the typed text is lost.

- [ ] The request body limit is raised to a generous value (for example 1 MiB) and kept as a named constant.
- [ ] A body that is not valid UTF-8 returns a 400 page instead of dropping the connection.
- [ ] A browser test saves notes of at least 100 KB containing newlines and non-ASCII text, and they round-trip through Markdown unchanged.
- [ ] A browser test confirms an oversized body still returns 413.

## Comments
