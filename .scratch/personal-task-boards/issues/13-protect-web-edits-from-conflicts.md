# 13: Protect web edits from conflicts

**What to build:** If a Markdown record changes after the owner opens it in the web editor, saving the stale form stops and shows a conflict the owner can resolve without losing either version.

**Blocked by:** 03: Edit task details; 12: Recognize direct Markdown edits.

**Status:** ready-for-agent

- [ ] A stale web save is rejected and does not overwrite the newer Markdown record.
- [ ] The browser shows the owner's unsaved values and the current record so the owner can choose how to resolve the conflict and retry.
- [ ] A save based on the current record succeeds, including after conflict resolution.
- [ ] Tests use two competing edits and verify the preserved record and browser conflict flow through public behavior.
