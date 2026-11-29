# 12: Recognize direct Markdown edits

**What to build:** The owner can edit board and task Markdown records outside the app and see valid changes reflected in the service. Invalid records remain untouched and are reported for repair; the SQLite index can be rebuilt from the records.

**Blocked by:** 02: Edit board details; 05: Nest subtasks; 08: Archive tasks; 09: Archive boards.

**Status:** ready-for-agent

- [x] Valid direct edits to board and task data appear in subsequent public operations and browser views without replacing the records with stale index contents.
- [x] Removing the SQLite index and rebuilding it from Markdown restores the same observable board and task state.
- [x] An invalid file is preserved byte-for-byte, yields a specific repair error, and is not treated as current data through a stale index entry.
- [x] Tests edit files externally, rebuild the index, and check validation through public operations using temporary data.

## Comments

- Implemented on `integration/personal-task-boards`. Verified direct board/task edits appear in service and browser reads, index deletion/rebuild preserves observable state, and invalid files remain byte-for-byte untouched while producing repair errors instead of stale reads. `python3 tools/style.py format`, `python3 tools/style.py lint`, and `python3 -m unittest discover -s tests -q` pass (36 tests).
