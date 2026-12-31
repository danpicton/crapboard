# crapboard

Use [uv](https://docs.astral.sh/uv/) from the repository root:

```bash
uv sync
mkdir -p ~/crapboard-data
uv run python -m crapboard.web --data-dir ~/crapboard-data
```

Open `http://127.0.0.1:8000`. Keep the data directory outside this source checkout.
Python 3.11 or later is required. The project has no third-party runtime dependencies.
You can set `CRAPBOARD_DATA_DIR` instead of passing `--data-dir` for either entry point.
Existing data can stay in its current directory; use that path for both the web and MCP services.

Choose another port with `--port`:

```bash
uv run python -m crapboard.web --data-dir ~/crapboard-data --port 8001
```

Open `http://127.0.0.1:8001`. You can also set `CRAPBOARD_PORT=8001` in the environment;
`--port` takes precedence. The default is `8000`. Use `--port 0` to select a free port and
read the actual URL from the startup message. Ports must be integers between `0` and `65535`.

## Private network browser access

To use the browser through a home network and private meshnet, provide one shared passphrase
in a readable file outside the source checkout and configure both HTTPS addresses:

```bash
uv run python -m crapboard.web --data-dir /path/to/data --host 0.0.0.0 \
  --auth-secret-file /path/to/crapboard-passphrase \
  --allowed-origin https://home.example.com \
  --allowed-origin https://mesh.example.com
```

Replace the example addresses with the exact browser addresses, including a port if one is
present in the URL. The HTTPS entry point must preserve the browser's `Host` header when
forwarding requests. TLS and network routing are configured separately; browsers should use
only the HTTPS addresses. A listener on a non-loopback address refuses to start without an
auth secret file. The existing unauthenticated `127.0.0.1` mode remains available for local
development. If an HTTPS gateway forwards to a loopback-bound app, configure the auth secret
and allowed origins there too; a loopback bind does not by itself make proxied access private.

`CRAPBOARD_AUTH_SECRET_FILE` can supply the secret-file path and
`CRAPBOARD_ALLOWED_ORIGINS` can supply a comma-separated list of origins instead of flags.
The file must contain a passphrase of at least 12 characters; a final newline is ignored.
A mounted secret file works without any deployment-specific app configuration.

Each hostname needs its own sign-in, even on the same device. A browser session lasts 30 days
from sign-in, survives ordinary restarts, and can be ended with **Sign out**. To revoke all
sessions, replace the passphrase file with a new passphrase and restart the app. Session
state is stored in `browser-auth.sqlite3` inside the data directory; board and task Markdown
files remain authoritative, and `index.sqlite3` remains rebuildable.

The MCP server remains a local stdio process using the same data directory. It does not use
browser authentication. Simultaneous browser and MCP operations coordinate through a lock
file in the data directory, so both processes can safely use the same records.

## MCP in Codex

Run the stdio MCP server with `uv run python -m crapboard.mcp --data-dir /path/to/data`.
It uses the same Markdown records and application service as the web interface; the web server
does not need to be running. Add this entry to `~/.codex/config.toml`, replacing both paths:

```toml
[mcp_servers.crapboard]
command = "uv"
args = ["run", "python", "-m", "crapboard.mcp", "--data-dir", "/path/to/data"]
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

## Invalid records

A board or task file that cannot be read or validated is left untouched on disk and skipped, along
with any task whose board, parent, or dependency is invalid. Everything else stays usable. The
browser shows a notice linking to `/invalid-records`, and the `list_invalid_records` MCP tool returns
the same list, with each file's path in the data directory and the reason. Repair the file and
the skipped records return on the next request; no restart is needed.

Opening or changing an invalid record returns an error. A task with an invalid subtask cannot be
marked Done or moved to another board until the subtask is repaired. If a file is too damaged to
show its parent, crapboard cannot apply that check.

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

## Container image

Stable version tags such as `v0.1.0` publish a Linux x86-64 image at
`ghcr.io/danpicton/crapboard` after CI passes. Use the version tag to pin a deployment.
`latest` is updated when a stable release is published.

Mount persistent storage at `/data` and make it writable by UID and GID `10001`.
Mount the passphrase file separately and make it readable by the same user.
The image listens on port 8000 and uses the same HTTPS origin settings as
[private network browser access](#private-network-browser-access). Set
`CRAPBOARD_AUTH_SECRET_FILE` to the path inside the container and configure
`CRAPBOARD_ALLOWED_ORIGINS` for the addresses used by browsers.

## GitHub setup

Require the `CI checks` status check for pull requests into `main`. GitHub lets you select
it after the workflow has run. Set the GHCR package visibility to **Public** in the package
settings after the first successful release to enable anonymous pulls.
