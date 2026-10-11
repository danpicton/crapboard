# 05: Nest subtasks

**What to build:** The owner can break a task into subtasks at any depth. Each subtask remains a full task on its parent's board, and parent completion reflects all descendants.

**Blocked by:** 03: Edit task details; 04: Track task status.

**Status:** ready-for-agent

- [ ] The owner can create and view nested subtasks at more than one level; each has its own status, title, notes, priority, and due date.
- [ ] A subtask cannot have a parent on another board or form a parent cycle.
- [ ] A parent cannot enter Done while any descendant is unfinished, and reopening a descendant reopens every Done ancestor that contains it.
- [ ] Public-operation tests verify deep nesting and completion rules; the browser exposes creation, hierarchy, and status changes.
