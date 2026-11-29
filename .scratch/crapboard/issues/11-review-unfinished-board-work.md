# 11: Review unfinished board work

**What to build:** The owner can review everything unfinished on one board, including tasks that are blocked or have unfinished subtasks, and see why they cannot be worked on yet.

**Blocked by:** 05: Nest subtasks; 07: Manage dependencies; 08: Archive tasks; 09: Archive boards.

**Status:** ready-for-agent

- [x] The board review shows every unfinished task on an active board, including blocked parents and blocked leaf tasks.
- [x] Each blocked task identifies unfinished dependencies; a parent with unfinished subtasks shows that outstanding work.
- [x] Done tasks and tasks on archived boards are excluded from the active review.
- [x] Public-operation tests verify that board review differs from What next eligibility; the browser presents the review and blocker explanations.

## Comments

- Implemented on `integration/personal-task-boards`. Verified active unfinished board review includes blocked parents and leaves with dependency/subtask explanations, while Done and archived work is excluded; browser review route covered. `python3 tools/style.py lint` and `python3 -m unittest discover -s tests -q` pass (33 tests).
