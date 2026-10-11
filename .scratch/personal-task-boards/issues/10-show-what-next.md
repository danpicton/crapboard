# 10: Show What next

**What to build:** The owner can open a What next view that ranks actionable tasks across active boards and, optionally, within one board, with an explanation of each score.

**Blocked by:** 02: Edit board details; 03: Edit task details; 05: Nest subtasks; 07: Manage dependencies; 08: Archive tasks; 09: Archive boards.

**Status:** ready-for-agent

- [ ] The view includes only unfinished, unarchived tasks on active boards with no unfinished subtasks or unfinished dependencies; an optional board filter uses the same rules.
- [ ] Results rank by `2 × board priority + task priority`, plus 6 if overdue, 4 if due today, or 2 if due within three days, using the local machine's calendar day.
- [ ] Each result shows the score components; ties have a stable, documented order, and the weights can later be changed without changing stored priorities.
- [ ] Public-operation tests use a controlled clock and cover overdue, today, near-due, no-due-date, blocked, nested, and archived cases; a browser check covers opening the view.
