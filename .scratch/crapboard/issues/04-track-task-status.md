# 04: Track task status

**What to build:** Every board shows shared To Do, Doing, and Done columns, and the owner can change a task's status using a control in the web interface.

**Blocked by:** 01: Create boards and tasks.

**Status:** ready-for-agent

- [x] Each active board displays its tasks in the correct To Do, Doing, or Done column, with the same status vocabulary on every board.
- [x] Changing a task's status updates its column and persists across restart.
- [x] Unknown statuses are rejected without altering the task.
- [x] An end-to-end browser check covers creating a board and task and changing status; public-operation tests cover persistence and invalid input.

## Comments

- Implemented on `integration/personal-task-boards`. Verified shared To Do/Doing/Done columns, browser status change, persistence after restart, and rejection of unknown status without mutation. `python3 tools/style.py format`, `python3 tools/style.py lint`, and `python3 -m unittest discover -s tests -q` pass (12 tests). The browser flow runs through the HTTP handler in memory because loopback binding is restricted here.
