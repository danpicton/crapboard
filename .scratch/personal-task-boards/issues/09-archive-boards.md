# 09: Archive boards

**What to build:** The owner can archive and restore a board, removing it and its tasks from active views without losing any records.

**Blocked by:** 01: Create boards and tasks.

**Status:** ready-for-agent

- [ ] The browser provides archive and restore actions for boards and a way to find archived boards for restoration.
- [ ] Archiving a board removes it and its tasks from active views; restoring it brings back the same board and task IDs, details, and statuses.
- [ ] Archiving a board does not erase its Markdown records or treat its unfinished tasks as Done.
- [ ] Public-operation tests cover persistence and restoration with tasks on the board.
