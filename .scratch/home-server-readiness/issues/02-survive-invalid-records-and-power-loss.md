# 02: Survive invalid records and power loss

**What to build:** Keep the web and MCP services usable when one Markdown record is invalid, and make record writes durable.

**Blocked by:** None.

**Status:** ready-for-agent

Today `rebuild_index` raises on the first invalid record, so every read fails for both browser and MCP until the file is repaired. `_save`, `move_task_tree`, and `commit_preview` write a temporary file and rename it without `fsync`, so a power cut can leave a truncated or empty `.md` file, which then takes the whole service down. Direct edits and sync tools can produce half-written files too.

Decision needed: how invalid records should behave. Suggested default: skip the record and anything that depends on it being valid (for example tasks whose `board_id` or `parent_id` points at it), and surface a list of invalid records with reasons in the browser and through an MCP tool, so the rest of the board stays usable.

- [x] One invalid board or task file no longer prevents reading or writing unrelated records.
- [x] Invalid records are visible to the owner in the browser and to agents through MCP, with the file path and reason.
- [x] Writes refuse to touch an invalid record rather than overwriting it.
- [x] Record writes `fsync` the temporary file before rename, and the directory after rename.
- [x] Tests cover an invalid record alongside valid ones, through the service, browser, and MCP.

## Comments

2026-12-30: The owner chose the suggested default: skip invalid records and anything linked to them, and list them with reasons at `/invalid-records` and through the `list_invalid_records` MCP tool. Implemented with one addition: a task with an invalid subtask cannot be marked Done or moved to another board, because either change could conflict with the subtask once it is repaired. This cannot be checked when a file is too damaged to show its parent.
