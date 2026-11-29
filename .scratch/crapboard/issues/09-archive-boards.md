# 09: Archive boards

**What to build:** The owner can archive and restore a board, removing it and its tasks from active views without losing any records.

**Blocked by:** 01: Create boards and tasks.

**Status:** ready-for-agent

- [x] The browser provides archive and restore actions for boards and a way to find archived boards for restoration.
- [x] Archiving a board removes it and its tasks from active views; restoring it brings back the same board and task IDs, details, and statuses.
- [x] Archiving a board does not erase its Markdown records or treat its unfinished tasks as Done.
- [x] Public-operation tests cover persistence and restoration with tasks on the board.

## Comments

- Implemented on `integration/personal-task-boards`. Verified archive/restore browser flow, archived-board recovery list, active board/task exclusion, and stable IDs/details/statuses and Markdown records after restart. `python3 tools/style.py format`, `python3 tools/style.py lint`, and `python3 -m unittest discover -s tests -q` pass (28 tests).
