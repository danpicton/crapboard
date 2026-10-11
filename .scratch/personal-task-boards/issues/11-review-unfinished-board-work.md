# 11: Review unfinished board work

**What to build:** The owner can review everything unfinished on one board, including tasks that are blocked or have unfinished subtasks, and see why they cannot be worked on yet.

**Blocked by:** 05: Nest subtasks; 07: Manage dependencies; 08: Archive tasks; 09: Archive boards.

**Status:** ready-for-agent

- [ ] The board review shows every unfinished task on an active board, including blocked parents and blocked leaf tasks.
- [ ] Each blocked task identifies unfinished dependencies; a parent with unfinished subtasks shows that outstanding work.
- [ ] Done tasks and tasks on archived boards are excluded from the active review.
- [ ] Public-operation tests verify that board review differs from What next eligibility; the browser presents the review and blocker explanations.
