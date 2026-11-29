# 13: Protect web edits from conflicts

**What to build:** If a Markdown record changes after the owner opens it in the web editor, saving the stale form stops and shows a conflict the owner can resolve without losing either version.

**Blocked by:** 03: Edit task details; 12: Recognize direct Markdown edits.

**Status:** ready-for-agent

- [x] A stale web save is rejected and does not overwrite the newer Markdown record.
- [x] The browser shows the owner's unsaved values and the current record so the owner can choose how to resolve the conflict and retry.
- [x] A save based on the current record succeeds, including after conflict resolution.
- [x] Tests use two competing edits and verify the preserved record and browser conflict flow through public behavior.

## Comments

- Implemented on `integration/personal-task-boards`. Verified stale board/task saves preserve newer Markdown, HTTP 409 shows both unsaved draft and current record, and retry with the current version succeeds. `python3 tools/style.py lint` and `python3 -m unittest discover -s tests -q` pass (39 tests).
