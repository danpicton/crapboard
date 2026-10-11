# 12: Recognize direct Markdown edits

**What to build:** The owner can edit board and task Markdown records outside the app and see valid changes reflected in the service. Invalid records remain untouched and are reported for repair; the SQLite index can be rebuilt from the records.

**Blocked by:** 02: Edit board details; 05: Nest subtasks; 08: Archive tasks; 09: Archive boards.

**Status:** ready-for-agent

- [ ] Valid direct edits to board and task data appear in subsequent public operations and browser views without replacing the records with stale index contents.
- [ ] Removing the SQLite index and rebuilding it from Markdown restores the same observable board and task state.
- [ ] An invalid file is preserved byte-for-byte, yields a specific repair error, and is not treated as current data through a stale index entry.
- [ ] Tests edit files externally, rebuild the index, and check validation through public operations using temporary data.
