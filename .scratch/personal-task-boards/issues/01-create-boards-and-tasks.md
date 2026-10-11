# 01: Create boards and tasks

**What to build:** The owner can start the service locally, create a board for an area of life, create a task on that board, and see both after restarting. Board and task Markdown records in a configurable data directory are authoritative, with SQLite used only as a rebuildable index. This first slice establishes the project manifest, root-level run and verification commands, and a working web interface.

**Blocked by:** None (can start immediately).

**Status:** ready-for-agent

- [x] The owner can configure a data directory, start the service, and create and view a board and a task through the browser.
- [x] A task belongs to exactly one board; boards and tasks have stable IDs independent of their names or record locations.
- [x] The created records survive a service restart as Markdown, and the SQLite index can be removed and rebuilt without losing them.
- [x] The repository documents working root-level run, test, formatter, and linter commands; focused integration coverage exercises the public board and task operations with temporary data.

## Comments

- Implemented on `integration/personal-task-boards`. Verified board and task creation through the HTTP handler, stable IDs and board association, Markdown persistence after restart, and index rebuild after deletion. `python3 tools/style.py lint` and `python3 -m unittest discover -s tests -v` pass (3 tests). The sandbox prevents binding a browser server, so the web flow was checked in memory through its public HTTP handler.
