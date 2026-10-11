# 02: Edit board details

**What to build:** The owner can rename a board and set its priority from 1 to 5 in the browser, then see those changes wherever the board appears.

**Blocked by:** 01: Create boards and tasks.

**Status:** ready-for-agent

- [ ] The owner can rename a board and set any valid priority from 1 to 5; the changes persist in its Markdown record and after restart.
- [ ] Invalid priorities are rejected with an understandable error and leave the existing board unchanged.
- [ ] Changing a board name preserves its stable ID and its tasks' association with the board.
- [ ] Tests exercise these outcomes through public operations and the web flow, without relying on storage internals.
