# 06: Move task trees

**What to build:** The owner can move a task and its descendants together to another board while preserving the task tree and stable IDs.

**Blocked by:** 05: Nest subtasks.

**Status:** ready-for-agent

- [ ] The browser lets the owner select a destination board for a task tree and shows the whole tree on that board after the move.
- [ ] Moving a task moves all descendants atomically, preserves their parent relationships and stable IDs, and does not leave cross-board parentage.
- [ ] A failed or invalid move leaves the original tree intact.
- [ ] Public-operation tests cover a tree with multiple nesting levels and persistence after restart.
