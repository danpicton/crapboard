# 08: Archive tasks

**What to build:** The owner can archive and restore a task so it leaves active views while its record and dependency links remain available.

**Blocked by:** 07: Manage dependencies.

**Status:** ready-for-agent

- [ ] The browser provides archive and restore actions, and an archived task leaves active task views without deleting its Markdown record.
- [ ] Restoring a task brings it back with the same stable ID, details, status, and dependency links.
- [ ] An archived unfinished prerequisite still blocks its dependents; an archived Done prerequisite remains complete.
- [ ] Public-operation tests cover archive, restore, and dependency behavior, including persistence after restart.
