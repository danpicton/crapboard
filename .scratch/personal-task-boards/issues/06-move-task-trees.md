# 06: Move task trees

**What to build:** The owner can move a task and its descendants together to another board while preserving the task tree and stable IDs.

**Blocked by:** 05: Nest subtasks.

**Status:** ready-for-agent

- [x] The browser lets the owner select a destination board for a task tree and shows the whole tree on that board after the move.
- [x] Moving a task moves all descendants atomically, preserves their parent relationships and stable IDs, and does not leave cross-board parentage.
- [x] A failed or invalid move leaves the original tree intact.
- [x] Public-operation tests cover a tree with multiple nesting levels and persistence after restart.

## Comments

- Implemented on `integration/personal-task-boards`. Verified browser destination selection, multi-level move with stable IDs and parent links, persistence after restart, and rollback for invalid destination and an injected mid-write failure. `python3 tools/style.py lint` and `python3 -m unittest discover -s tests -q` pass (20 tests).
