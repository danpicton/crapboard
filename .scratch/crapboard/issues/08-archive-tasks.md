# 08: Archive tasks

**What to build:** The owner can archive and restore a task so it leaves active views while its record and dependency links remain available.

**Blocked by:** 07: Manage dependencies.

**Status:** ready-for-agent

- [x] The browser provides archive and restore actions, and an archived task leaves active task views without deleting its Markdown record.
- [x] Restoring a task brings it back with the same stable ID, details, status, and dependency links.
- [x] An archived unfinished prerequisite still blocks its dependents; an archived Done prerequisite remains complete.
- [x] Public-operation tests cover archive, restore, and dependency behavior, including persistence after restart.

## Comments

- Implemented on `integration/personal-task-boards`. Verified archive/restore controls, active-view exclusion, record and link preservation across restart, and unfinished versus Done archived prerequisite behavior. `python3 tools/style.py lint` and `python3 -m unittest discover -s tests -q` pass (26 tests).
