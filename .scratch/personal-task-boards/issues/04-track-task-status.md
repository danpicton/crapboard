# 04: Track task status

**What to build:** Every board shows shared To Do, Doing, and Done columns, and the owner can change a task's status using a control in the web interface.

**Blocked by:** 01: Create boards and tasks.

**Status:** ready-for-agent

- [ ] Each active board displays its tasks in the correct To Do, Doing, or Done column, with the same status vocabulary on every board.
- [ ] Changing a task's status updates its column and persists across restart.
- [ ] Unknown statuses are rejected without altering the task.
- [ ] An end-to-end browser check covers creating a board and task and changing status; public-operation tests cover persistence and invalid input.
