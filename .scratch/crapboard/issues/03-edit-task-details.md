# 03: Edit task details

**What to build:** The owner can edit a task's title and Markdown notes, set priority from 1 to 5, and set or clear an optional due date in the browser.

**Blocked by:** 01: Create boards and tasks.

**Status:** ready-for-agent

- [x] Title, notes, priority, and due date changes persist in the task's Markdown record and appear after restart.
- [x] The owner can clear a due date without clearing other task details.
- [x] Invalid priorities and dates are rejected without changing the saved task.
- [x] Public-operation and web checks cover editing and validation as user-visible behavior.

## Comments

- Implemented on `integration/personal-task-boards`. Verified title, Markdown notes, priority, and due date edits across restart; clearing the date; and invalid values preserving the saved task. Browser form and error behavior are covered. `python3 tools/style.py format`, `python3 tools/style.py lint`, and `python3 -m unittest discover -s tests -q` pass (10 tests).
