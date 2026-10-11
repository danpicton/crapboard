# 02: Edit board details

**What to build:** The owner can rename a board and set its priority from 1 to 5 in the browser, then see those changes wherever the board appears.

**Blocked by:** 01: Create boards and tasks.

**Status:** ready-for-agent

- [x] The owner can rename a board and set any valid priority from 1 to 5; the changes persist in its Markdown record and after restart.
- [x] Invalid priorities are rejected with an understandable error and leave the existing board unchanged.
- [x] Changing a board name preserves its stable ID and its tasks' association with the board.
- [x] Tests exercise these outcomes through public operations and the web flow, without relying on storage internals.

## Comments

- Implemented on `integration/personal-task-boards`. Verified all priorities 1–5, invalid input preserving the record, stable ID and task association after restart, and the browser edit flow. `python3 -m unittest discover -s tests -v` passes (7 tests); `python3 tools/style.py lint` passes.
