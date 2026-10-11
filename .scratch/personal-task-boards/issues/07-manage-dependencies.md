# 07: Manage dependencies

**What to build:** The owner can link tasks to prerequisites on any board and see why work is blocked. Dependency rules apply when status changes, including after a prerequisite reopens.

**Blocked by:** 03: Edit task details; 04: Track task status.

**Status:** ready-for-agent

- [ ] The owner can add and remove cross-board dependencies in the browser; direct and indirect dependency cycles are rejected without changing records.
- [ ] An unfinished prerequisite prevents a new transition of its dependent to Doing or Done, while the dependent's other details remain editable.
- [ ] Reopening a prerequisite marks existing Doing or Done dependents as blocked without silently changing their statuses.
- [ ] Blocked tasks show their unmet prerequisites, and public-operation tests cover these rules across boards.
