# Personal task boards

Status: ready-for-agent

## Problem Statement

I need one place to manage personal work across areas of life. A flat task list loses the relationship between boards, subtasks, priorities, deadlines, and dependencies. I also want to edit my data as Markdown and ask an AI assistant what matters now without giving up control of the underlying records.

## Solution

Build a single-user service on my machine with a web interface for boards and tasks and an MCP interface for an existing assistant, initially Codex. Boards organize tasks by area of life. Tasks have status, priority, optional due dates, Markdown notes, arbitrarily nested subtasks, and cross-board dependencies. A ranked What next view suggests actionable tasks; board questions can show all unfinished work and explain blockers. Board and task Markdown files are authoritative, while SQLite provides a rebuildable query index.

## User Stories

1. As the owner, I want to create a board for an area of life, so that its work has a clear home.
2. As the owner, I want to rename and prioritize a board, so that its name and importance stay current.
3. As the owner, I want to see my active boards together, so that I can choose an area to review.
4. As the owner, I want to archive and restore a board with its tasks, so that inactive work leaves active views without losing its records.
5. As the owner, I want to create a task on one board, so that I can capture work quickly.
6. As the owner, I want to edit a task's title and Markdown notes, so that its context stays useful.
7. As the owner, I want to set a task priority from 1 to 5, so that important work ranks higher.
8. As the owner, I want to set or clear an optional due date, so that time-sensitive work is visible.
9. As the owner, I want shared To Do, Doing, and Done columns on every board, so that status is consistent.
10. As the owner, I want to change task status from the web interface, so that I can track progress without editing a file manually.
11. As the owner, I want to create subtasks at any depth, so that large tasks can be broken down as far as needed.
12. As the owner, I want a subtask to behave as a full task, so that it can have its own status, priority, due date, notes, and dependencies.
13. As the owner, I want subtasks to remain on their parent's board, so that a task tree stays together.
14. As the owner, I want to move a task and its descendants between boards, so that work can be reorganized without breaking the tree.
15. As the owner, I want a parent to become Done only after all its subtasks are Done, so that completion reflects the whole task tree.
16. As the owner, I want a Done parent to reopen when one of its subtasks reopens, so that the tree remains accurate.
17. As the owner, I want to link a task to prerequisites on any board, so that cross-area dependencies are visible.
18. As the owner, I want circular dependencies rejected, so that blocked work can always be understood.
19. As the owner, I want an unfinished prerequisite to block starting or completing its dependent task, so that status reflects what can proceed.
20. As the owner, I want to edit a blocked task's details, so that I can prepare it while waiting.
21. As the owner, I want a reopened prerequisite to block its dependents again without silently changing their current status, so that completed work is not erased.
22. As the owner, I want blocked tasks to show their unmet prerequisites, so that I know what to resolve.
23. As the owner, I want to archive and restore a task, so that obsolete work leaves active views but remains recoverable.
24. As the owner, I want an archived unfinished prerequisite to keep its dependent blocked, so that archiving does not imply completion.
25. As the owner, I want a What next view ranked by board priority, task priority, and due date, so that I can choose useful work across boards.
26. As the owner, I want What next to include only unfinished, unarchived tasks with no unfinished subtasks or unfinished dependencies, so that suggestions are actionable.
27. As the owner, I want to ask what I can work on within one board, so that suggestions fit the area I choose.
28. As the owner, I want to ask what remains on a board and see blocked tasks explained, so that I can review all outstanding work.
29. As the owner, I want the ranking factors visible, so that I can understand and later tune the order.
30. As the owner, I want my board and task records in a configurable folder outside the app's source, so that my personal data stays separate from code.
31. As the owner, I want edits to those Markdown files to appear in the app, so that I can use other editors.
32. As the owner, I want the app to preserve an invalid file and show a repair error, so that malformed data is not silently rewritten.
33. As the owner, I want the web editor to stop a save when its file changed elsewhere, so that I can resolve the conflict without losing either edit.
34. As the owner, I want the SQLite index rebuilt from Markdown, so that deleting or rebuilding the index cannot destroy my records.
35. As the owner, I want Codex to read boards, tasks, blockers, and ranked suggestions through MCP, so that I can ask natural-language questions about my work.
36. As the owner, I want Codex to create or update one task on an explicit request, so that capture and maintenance are quick.
37. As the owner, I want bulk or destructive AI changes previewed for confirmation, so that an assistant cannot make widespread changes unnoticed.
38. As the owner, I want to use the service locally in a browser, so that the first version works without remote hosting or accounts.

## Implementation Decisions

- Build one local, single-user service. The first web interface has a board list, shared status columns, task and subtask editing, and a ranked What next view. A status control is sufficient; drag-and-drop is optional.
- Use one application service boundary for board and task operations. The web and MCP interfaces call the same operations and enforce the same domain rules.
- Give boards and tasks stable IDs. Each task belongs to exactly one board and has at most one parent. Task trees may nest without a fixed depth. Moves preserve the same-board relationship between parents and descendants.
- Use To Do, Doing, and Done for all boards. A parent cannot enter Done while any descendant is unfinished. Reopening a descendant reopens any Done ancestors.
- Allow dependencies across boards and reject dependency cycles. An unfinished dependency prevents a new transition to Doing or Done but does not prevent editing. If a dependency is reopened, an already Doing or Done dependent keeps its status, shows a blocked warning, and is excluded from actionable suggestions until unblocked.
- Archive rather than permanently delete in the first version. An archived board and its tasks leave active views together. An archived unfinished prerequisite still blocks its dependents; an archived Done prerequisite remains complete.
- Use board and task priorities from 1 to 5. Rank actionable tasks by `2 × board priority + task priority`, plus 6 if overdue, 4 if due today, or 2 if due within three days. Dates use the local machine's calendar day. Show score components and make the weights configurable later without changing the stored priority values.
- Treat What next as a ranked list of unfinished, unarchived tasks that have no unfinished subtasks or unfinished dependencies. Board-wide review queries include all unfinished tasks, including blocked tasks with explanations. Archived boards and their tasks are excluded from active queries.
- Keep board and task content and metadata in Markdown files in a configurable data directory. Use SQLite only as an index that can be rebuilt from those files, as recorded in the source-of-truth ADR. Store references by stable ID so names and file paths can change.
- Reflect direct file edits in the service after validation. Keep invalid files untouched and surface their errors rather than guessing at repairs or treating stale index data as current. Reject a stale web save and present a conflict to resolve.
- Expose read and mutation capabilities through MCP for an existing assistant, initially Codex. Explicit single-item changes may apply immediately. Bulk and destructive operations require a preview and a separate confirmed commit step. Both interfaces use the same validation and conflict rules.
- The language and framework are open implementation choices. Prefer a small stack that can run locally and exercise the shared service boundary end to end.

## Testing Decisions

- Use one primary integration seam: public board and task operations through the application service with a temporary Markdown data directory and a real rebuildable SQLite index. Test observable state, errors, and records on disk rather than private functions or SQL details.
- Cover task creation, arbitrary nesting, board moves, status transitions, dependency cycles, cross-board blockers, reopening, archiving, and the difference between actionable suggestions and board-wide review.
- Cover ranking with fixed priorities and dates, including overdue, today, near-due, and no due date. Use a controlled clock so results are deterministic.
- Cover direct Markdown edits, index rebuilds, invalid files, and stale-save conflicts through the same public operations.
- Add thin contract checks for web and MCP adapters to prove they call the shared rules, plus one browser flow for creating a board and task, changing status, and viewing What next.
- No application code or existing test suite is present, so there is no prior test pattern to preserve. Tests should describe user-visible behavior and avoid mirroring implementation structure.

## Out of Scope

- Multi-user accounts, permissions, remote hosting, and synchronization between devices.
- Per-board workflow columns, a separate mobile app, and required drag-and-drop.
- Autonomous task execution by AI; the assistant reads and edits task records on request.
- Recurring tasks, reminders, notifications, and permanent deletion.
- A general-purpose chat interface inside the web app; the first assistant interaction is through MCP.

## Further Notes

The repository currently contains the contributor guide, domain glossary, and Markdown source-of-truth ADR, but no application code or test infrastructure. The configured issue tracker is local Markdown; this spec is marked `ready-for-agent`. The next step is to split it into implementation tickets with blocking relationships.
