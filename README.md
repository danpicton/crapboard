# Personal task boards

Use [uv](https://docs.astral.sh/uv/) from the repository root:

```bash
uv sync
mkdir -p ~/taskboards-data
uv run python -m taskboards.web --data-dir ~/taskboards-data
```

Open `http://127.0.0.1:8000`. Keep the data directory outside this source checkout.
Python 3.11 or later is required. The project has no third-party runtime dependencies.

## MCP in Codex

Run the stdio MCP server with `uv run python -m taskboards.mcp --data-dir /path/to/data`.
It uses the same Markdown records and application service as the web interface; the web server
does not need to be running. Add this entry to `~/.codex/config.toml`, replacing both paths:

```toml
[mcp_servers.taskboards]
command = "uv"
args = ["run", "python", "-m", "taskboards.mcp", "--data-dir", "/path/to/data"]
cwd = "/absolute/path/to/crapboard"
```

The read tools list active boards and tasks by default. `include_archived` reveals archived
records in the list tools; individual get tools can read an archived record by ID. The
`unmet_dependencies` and `board_review` tools explain blocked work. `what_next` returns ranked
actionable tasks with each score component and accepts an optional board ID.

On an explicit single-item request, `create_board`, `update_board`, `create_task`, and
`update_task` write through the same service as the browser. Create tools return the stable
ID and record `version`. Fetch an existing board or task with `get_board` or `get_task` to get
its current `version`, then pass that as `expected_version` to an update. A stale version
returns a conflict error. `update_task` accepts title, Markdown notes, priority, due date,
parent ID, status, and the complete dependency ID list. Omit a field to leave it unchanged;
pass `null` to clear a due date or parent. Invalid status, blockers, dependency cycles, and
other validation failures return tool errors without saving the update.

The process speaks MCP over stdin and stdout, so stdout is reserved for protocol messages.
Invalid Markdown records remain on disk and appear as tool errors until repaired.

## MCP changes

`create_board` and `create_task` make one explicit change. Read a board or task first to get its
`version`, then pass that value as `expected_version` to `update_board` or `update_task`.
Stale updates return an error with the current version.

Use `preview_changes` for archives and bulk edits. Pass a nonempty `operations` array; each
entry has an `action` and a board or task ID. Updates also have a `changes` object. For example:

```json
{"operations":[{"action":"update_task","task_id":"TASK_ID","changes":{"priority":5}},{"action":"archive_task","task_id":"OTHER_TASK_ID"}]}
```

The response lists each proposed record and returns a `preview_id`. Review it, then call
`commit_preview` with that ID and `confirm: true`. A changed Markdown record rejects the commit;
create a new preview before retrying. Supported actions are `update_board`, `update_task`,
`archive_board`, `restore_board`, `archive_task`, and `restore_task`.

Run `uv run python -m unittest discover -s tests -v` for the service, browser, and MCP checks.
Run `uv run python tools/style.py format` and `uv run python tools/style.py lint` for formatting and linting.
