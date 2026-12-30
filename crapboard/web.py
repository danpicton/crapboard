"""Small local browser interface for board and task capture."""

import argparse
import hmac
import html
import ipaddress
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from http.cookies import SimpleCookie
from urllib.parse import parse_qs, quote, urlparse

from .auth import BrowserAuth, COOKIE_NAME
from .service import ConflictError, Crapboard


def _task_edit_form(task_id, values, version):
    due_date = values["due_date"] or ""
    return (
        f'<form class="task-form" method="post" action="/tasks/{quote(task_id)}">'
        f'<input type="hidden" name="version" value="{html.escape(version, quote=True)}">'
        f'<label>Title <input name="title" required '
        f'value="{html.escape(values["title"], quote=True)}"></label>'
        f'<label>Notes <textarea name="notes">{html.escape(values["notes"])}</textarea></label>'
        f'<label>Priority <input name="priority" type="number" min="1" max="5" '
        f'required value="{html.escape(str(values["priority"]), quote=True)}"></label>'
        f'<label>Due date <input name="due_date" type="date" '
        f'value="{html.escape(due_date, quote=True)}"></label>'
        '<button>Save task</button></form>'
    )


def _board_edit_form(board_id, values, version):
    return (
        f'<form method="post" action="/boards/{quote(board_id)}">'
        f'<input type="hidden" name="version" value="{html.escape(version, quote=True)}">'
        f'<input name="name" aria-label="Board name" required '
        f'value="{html.escape(values["name"], quote=True)}">'
        f'<input name="priority" aria-label="Board priority" type="number" '
        f'min="1" max="5" required value="{html.escape(str(values["priority"]), quote=True)}">'
        '<button>Save board</button></form>'
    )


def _version_field(version):
    return f'<input type="hidden" name="version" value="{html.escape(version, quote=True)}">'


def _retry_action_form(path, label, fields, version):
    inputs = _version_field(version) + "".join(
        f'<input type="hidden" name="{html.escape(key, quote=True)}" '
        f'value="{html.escape(value, quote=True)}">'
        for key, value in fields.items() if key != "version"
    )
    return (f'<form method="post" action="{html.escape(path, quote=True)}">'
            f'{inputs}<button>{html.escape(label)}</button></form>')


def _page(title, content):
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<title>{html.escape(title)} · crapboard</title>
<style>body{{font:1rem system-ui,sans-serif;max-width:52rem;margin:2rem auto;padding:0 1rem;color:#243041}}
a{{color:#174a85}}form{{display:flex;flex-wrap:wrap;gap:.5rem;margin:1rem 0}}
header form{{display:inline-flex;margin:0}}
input,textarea,button{{font:inherit;padding:.5rem}}
input{{flex:1;min-width:0}}
button{{background:#174a85;color:white;border:0;border-radius:.3rem;cursor:pointer}}
textarea{{min-height:8rem}}.task-form{{flex-direction:column}}
li{{padding:.4rem 0}}.card{{border:1px solid #d7dce3;border-radius:.5rem;padding:1rem;margin:1rem 0}}
.columns{{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:1rem}}
.column{{border:1px solid #d7dce3;border-radius:.5rem;padding:0 1rem}}
@media(max-width:40rem){{.columns{{grid-template-columns:1fr}}}}
</style></head><body><header><a href="/">crapboard</a> · <a href="/what-next">What next</a>
</header>{content}</body></html>"""


def _invalid_notice(invalid):
    if not invalid:
        return ""
    noun = "invalid record" if len(invalid) == 1 else "invalid records"
    return (f'<p class="card"><strong>Some work may be missing:</strong> '
            f'<a href="/invalid-records">{len(invalid)} {noun}</a> to repair.</p>')


def _task_tree(tasks, parent_id=None):
    known_ids = {task["id"] for task in tasks}
    children = [task for task in tasks if task["parent_id"] == parent_id or
                (parent_id is None and task["parent_id"] not in known_ids)]
    if not children:
        return ""
    return "<ul>" + "".join(
        f'<li><a href="/tasks/{quote(task["id"])}">{html.escape(task["title"])}</a> '
        f'<small>{html.escape(task["status"])}</small>'
        f'{_task_tree(tasks, task["id"])}</li>' for task in children
    ) + "</ul>"


def make_handler(service, auth=None):
    class Handler(BaseHTTPRequestHandler):
        def _send(self, status, body, location=None, cookie=None):
            if auth is not None:
                session = getattr(self, "_session", None)
                if session:
                    logout = ('<form method="post" action="/sign-out">'
                              '<button>Sign out</button></form>')
                    body = body.replace("</header>", logout + "</header>")
                    csrf = ('<input type="hidden" name="_csrf" value="'
                            + html.escape(session["csrf"], quote=True) + '">')
                    body = body.replace("</form>", csrf + "</form>")
            encoded = body.encode("utf-8", "replace")
            self.send_response(status)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(encoded)))
            if auth is not None:
                self.send_header("Cache-Control", "no-store")
                self.send_header("X-Content-Type-Options", "nosniff")
                self.send_header("Referrer-Policy", "same-origin")
                self.send_header("Content-Security-Policy", "default-src 'none'; "
                                 "style-src 'unsafe-inline'; form-action 'self'; "
                                 "base-uri 'none'; frame-ancestors 'none'")
            if location:
                self.send_header("Location", location)
            if cookie:
                self.send_header("Set-Cookie", cookie)
            self.end_headers()
            self.wfile.write(encoded)

        def _browser_context(self):
            self._session = None
            if auth is None:
                return True
            self._origin = auth.origin_for_host(self.headers.get("Host", ""))
            if self._origin is None:
                self._send(421, _page("Unknown host", "<h1>Unknown host</h1>"))
                return False
            cookie = SimpleCookie()
            try:
                cookie.load(self.headers.get("Cookie", ""))
            except Exception:
                return True
            token = cookie[COOKIE_NAME].value if COOKIE_NAME in cookie else None
            self._session = auth.session(token, self._origin)
            return True

        def _sign_in_page(self, message="", status=200):
            content = ('<h1>Sign in</h1>' + message
                       + '<form method="post" action="/sign-in">'
                       '<label>Passphrase <input name="passphrase" type="password" '
                       'autocomplete="current-password" required></label>'
                       '<button>Sign in</button></form>')
            self._send(status, _page("Sign in", content))

        def do_GET(self):
            if not self._browser_context():
                return
            if auth is not None and self._session and urlparse(self.path).path == "/sign-in":
                self._send(303, "", "/")
                return
            if auth is not None and not self._session:
                if urlparse(self.path).path == "/sign-in":
                    self._sign_in_page()
                else:
                    self._send(303, "", "/sign-in")
                return
            try:
                self._do_GET()
            except ValueError as error:
                self._send(400, _page("Invalid record", f"<h1>{html.escape(str(error))}</h1>"))

        def _do_GET(self):
            parsed = urlparse(self.path)
            path = parsed.path
            if path == "/invalid-records":
                invalid = service.list_invalid_records()
                items = "".join(f'<li><code>{html.escape(item["path"])}</code>: '
                                f'{html.escape(item["reason"])}</li>' for item in invalid)
                content = "<h1>Invalid records</h1>" + (
                    '<p>These files in the data directory are left out of boards and tasks. '
                    'They have not been changed. Repair a file and reload to bring it back.</p>'
                    f'<ul>{items}</ul>' if invalid else "<p>No invalid records.</p>")
                self._send(200, _page("Invalid records", content))
                return
            if path == "/what-next":
                board_id = parse_qs(parsed.query).get("board_id", [None])[0]
                try:
                    suggestions = service.what_next(board_id)
                except KeyError:
                    self._send(404, _page("Not found", "<h1>Board not found</h1>"))
                    return
                items = "".join(
                    f'<li><a href="/tasks/{quote(item["task"]["id"])}">'
                    f'{html.escape(item["task"]["title"])}</a> '
                    f'(<a href="/boards/{quote(item["board"]["id"])}">'
                    f'{html.escape(item["board"]["name"])}</a>) '
                    f'<strong>Score: {item["score"]}</strong> '
                    f'<small>Board priority: {item["score_components"]["board_priority"]}; '
                    f'Task priority: {item["score_components"]["task_priority"]}; '
                    f'Due date: {item["score_components"]["due_date"]}</small></li>'
                    for item in suggestions
                )
                heading = "What next"
                if board_id is not None:
                    heading += " · " + service.get_board(board_id)["name"]
                content = (f'<h1>{html.escape(heading)}</h1>'
                           + _invalid_notice(service.list_invalid_records()) +
                           '<p>Score = 2 × board priority + task priority; '
                           'overdue +6, due today +4, due within three days +2. '
                           'Ties use due date, title, then task ID.</p>'
                           f'<ol>{items}</ol>')
                self._send(200, _page(heading, content))
                return
            if path == "/":
                boards = service.list_boards()
                items = "".join(
                    f'<li><a href="/boards/{quote(board["id"])}">'
                    f'{html.escape(board["name"])}</a> '
                    f'<small>Priority: {board["priority"]}</small></li>'
                    for board in boards
                )
                content = (
                    "<h1>Boards</h1>" + _invalid_notice(service.list_invalid_records())
                    + "<ul>" + items + "</ul>"
                    '<p><a href="/boards/archived">Archived boards</a></p>'
                    '<form method="post" action="/boards">'
                    '<input name="name" aria-label="Board name" required placeholder="New board name">'
                    '<button>Create board</button></form>'
                )
                self._send(200, _page("Boards", content))
                return
            if path == "/boards/archived":
                boards = [board for board in service.list_boards(include_archived=True)
                          if board.get("archived", False)]
                items = "".join(
                    f'<li><a href="/boards/{quote(board["id"])}">'
                    f'{html.escape(board["name"])}</a></li>' for board in boards
                )
                self._send(200, _page("Archived boards", "<h1>Archived boards</h1><ul>"
                                      + items + "</ul>"))
                return
            if path.startswith("/boards/") and path.endswith("/review"):
                board_id = path.removeprefix("/boards/").removesuffix("/review")
                try:
                    board = service.get_board(board_id)
                    review = service.board_review(board_id)
                except KeyError:
                    self._send(404, _page("Not found", "<h1>Board not found</h1>"))
                    return
                items = ""
                for entry in review:
                    task = entry["task"]
                    explanations = ""
                    for label, key in (("Unfinished dependencies", "unfinished_dependencies"),
                                       ("Unfinished subtasks", "unfinished_subtasks")):
                        if entry[key]:
                            links = ", ".join(
                                f'<a href="/tasks/{quote(item["id"])}">'
                                f'{html.escape(item["title"])}</a>' for item in entry[key]
                            )
                            explanations += f'<p>{label}: {links}</p>'
                    items += (f'<li><a href="/tasks/{quote(task["id"])}">'
                              f'{html.escape(task["title"])}</a> '
                              f'<small>{html.escape(task["status"])}</small>'
                              f'{explanations}</li>')
                content = (f'<h1>Unfinished work · {html.escape(board["name"])}</h1>'
                           + _invalid_notice(service.list_invalid_records()) +
                           f'<p><a href="/boards/{quote(board_id)}">Back to board</a></p>'
                           f'<ul>{items}</ul>')
                self._send(200, _page("Unfinished work", content))
                return
            if path.startswith("/tasks/"):
                task_id = path.removeprefix("/tasks/")
                try:
                    task = service.get_task(task_id)
                    board = service.get_board(task["board_id"])
                    tasks = service.list_tasks(board["id"])
                except KeyError:
                    self._send(404, _page("Not found", "<h1>Task not found</h1>"))
                    return
                parent_link = ""
                if task["parent_id"]:
                    parent = service.get_task(task["parent_id"])
                    parent_link = (f'<p>Subtask of <a href="/tasks/{quote(parent["id"])}">'
                                   f'{html.escape(parent["title"])}</a></p>')
                prerequisites = [service.get_task(item) for item in task["dependencies"]]
                unmet = service.unmet_dependencies(task_id)
                version = service.record_version("tasks", task_id)
                dependency_items = "".join(
                    f'<li><a href="/tasks/{quote(item["id"])}">'
                    f'{html.escape(item["title"])}</a> '
                    f'<small>{html.escape(item["status"])}</small>'
                    f'<form method="post" action="/tasks/{quote(task_id)}/dependencies/remove">'
                    f'{_version_field(version)}'
                    f'<input type="hidden" name="dependency_id" value="{item["id"]}">'
                    '<button>Remove</button></form></li>' for item in prerequisites
                )
                available = [item for board_item in service.list_boards()
                             for item in service.list_tasks(board_item["id"])
                             if item["id"] != task_id and item["id"] not in task["dependencies"]]
                dependency_options = "".join(
                    f'<option value="{item["id"]}">'
                    f'{html.escape(service.get_board(item["board_id"])["name"])}: '
                    f'{html.escape(item["title"])}</option>' for item in available
                )
                blocker_warning = ""
                if unmet:
                    blocker_warning = '<p><strong>Blocked by:</strong> ' + ", ".join(
                        f'<a href="/tasks/{quote(item["id"])}">{html.escape(item["title"])}</a>'
                        for item in unmet
                    ) + '</p>'
                content = parent_link + (
                    f'<p><a href="/boards/{quote(board["id"])}">'
                    f'{html.escape(board["name"])}</a></p>'
                    f'<h1>{html.escape(task["title"])}</h1>'
                    f'<form method="post" action="/tasks/{quote(task_id)}/status">'
                    f'{_version_field(version)}'
                    '<label>Status <select name="status" aria-label="Task status">'
                    + "".join(
                        f'<option value="{status}"'
                        f'{" selected" if task["status"] == status else ""}>{status}</option>'
                        for status in ("To Do", "Doing", "Done")
                    )
                    + '</select></label><button>Change status</button></form>'
                    + _task_edit_form(task_id, task, version)
                )
                action = "restore" if task["archived"] else "archive"
                label = "Restore task" if task["archived"] else "Archive task"
                if task["archived"]:
                    content = '<p><strong>Archived task</strong></p>' + content
                content += (f'<form method="post" action="/tasks/{quote(task_id)}/{action}">'
                            f'{_version_field(version)}'
                            f'<button>{label}</button></form>')
                content += '<h2>Subtasks</h2>' + _task_tree(tasks, task_id) + (
                    '<form method="post" action="/tasks">'
                    f'<input type="hidden" name="board_id" value="{html.escape(board["id"])}">'
                    f'<input type="hidden" name="parent_id" value="{html.escape(task_id)}">'
                    '<input name="title" aria-label="Subtask title" required '
                    'placeholder="New subtask title"><button>Create subtask</button></form>'
                )
                content += (blocker_warning + '<h2>Prerequisites</h2><ul>' + dependency_items + '</ul>')
                if available:
                    content += (
                        f'<form method="post" action="/tasks/{quote(task_id)}/dependencies">'
                        f'{_version_field(version)}'
                        '<label>Add prerequisite <select name="dependency_id">'
                        f'{dependency_options}</select></label><button>Add</button></form>'
                    )
                destinations = [other for other in service.list_boards()
                                if other["id"] != board["id"]]
                if destinations:
                    options = "".join(
                        f'<option value="{html.escape(other["id"], quote=True)}">'
                        f'{html.escape(other["name"])}</option>' for other in destinations
                    )
                    content += (
                        f'<form method="post" action="/tasks/{quote(task_id)}/move">'
                        f'{_version_field(version)}'
                        '<label>Move task tree to board '
                        f'<select name="destination_board_id">{options}</select></label>'
                        '<button>Move task tree</button></form>'
                    )
                self._send(200, _page(task["title"], content))
                return
            if path.startswith("/boards/"):
                board_id = path.removeprefix("/boards/")
                try:
                    board = service.get_board(board_id)
                    tasks = service.list_tasks(board_id)
                except KeyError:
                    self._send(404, _page("Not found", "<h1>Board not found</h1>"))
                    return
                if board.get("archived", False):
                    content = (
                        f'<h1>{html.escape(board["name"])}</h1>'
                        '<p>This board is archived.</p>'
                        f'<form method="post" action="/boards/{quote(board_id)}/restore">'
                        f'{_version_field(service.record_version("boards", board_id))}'
                        '<button>Restore board</button></form>'
                    )
                    self._send(200, _page(board["name"], content))
                    return
                columns = "".join(
                    f'<section class="column"><h2>{status}</h2><ul>'
                    + "".join(
                        f'<li><a href="/tasks/{quote(task["id"])}">'
                        f'{html.escape(task["title"])}</a></li>'
                        for task in tasks if task["status"] == status
                    )
                    + '</ul></section>'
                    for status in ("To Do", "Doing", "Done")
                )
                archived = [task for task in service.list_tasks(board_id, include_archived=True)
                            if task["archived"]]
                content = (
                    f'<h1>{html.escape(board["name"])}</h1>'
                    + _invalid_notice(service.list_invalid_records()) +
                    f'<p>Priority: {board["priority"]}</p>'
                    f'<p><a href="/what-next?board_id={quote(board_id)}">'
                    'What next on this board</a></p>'
                    f'<p><a href="/boards/{quote(board_id)}/review">'
                    'Review unfinished work</a></p>'
                    + _board_edit_form(board_id, board, service.record_version("boards", board_id))
                    +
                    f'<form method="post" action="/boards/{quote(board_id)}/archive">'
                    f'{_version_field(service.record_version("boards", board_id))}'
                    '<button>Archive board</button></form>'
                    f'<div class="columns">{columns}</div>'
                    f'<section><h2>Task hierarchy</h2>{_task_tree(tasks)}</section>'
                    '<form method="post" action="/tasks">'
                    f'<input type="hidden" name="board_id" value="{html.escape(board_id)}">'
                    '<input name="title" aria-label="Task title" required placeholder="New task title">'
                    '<button>Create task</button></form>'
                )
                if archived:
                    content += '<section><h2>Archived tasks</h2><ul>' + "".join(
                        f'<li><a href="/tasks/{quote(task["id"])}">'
                        f'{html.escape(task["title"])}</a></li>' for task in archived
                    ) + '</ul></section>'
                self._send(200, _page(board["name"], content))
                return
            self._send(404, _page("Not found", "<h1>Not found</h1>"))

        def do_POST(self):
            if not self._browser_context():
                return
            try:
                length = int(self.headers.get("Content-Length", "0"))
            except ValueError:
                length = -1
            if not 0 <= length <= 8192:
                self._send(413, _page("Too large", "<h1>Request too large</h1>"))
                return
            fields = parse_qs(self.rfile.read(length).decode("utf-8"), keep_blank_values=True)
            path = urlparse(self.path).path
            if auth is not None:
                if path == "/sign-in":
                    if not auth.source_matches(self.headers, self._origin):
                        self._send(403, _page("Forbidden", "<h1>Invalid request origin</h1>"))
                        return
                    token, retry = auth.sign_in(fields.get("passphrase", [""])[0], self._origin)
                    if retry:
                        self._sign_in_page("<p>Try again shortly.</p>", status=429)
                    elif token is None:
                        self._sign_in_page("<p>Incorrect passphrase.</p>", status=401)
                    else:
                        cookie = (f"{COOKIE_NAME}={token}; Path=/; Secure; HttpOnly; "
                                  f"SameSite=Lax; Max-Age={30 * 24 * 60 * 60}")
                        self._send(303, "", "/", cookie)
                    return
                if not self._session:
                    self._send(303, "", "/sign-in")
                    return
                if ((self.headers.get("Origin") or self.headers.get("Referer"))
                        and not auth.source_matches(self.headers, self._origin)):
                    self._send(403, _page("Forbidden", "<h1>Invalid request origin</h1>"))
                    return
                if not hmac.compare_digest(fields.get("_csrf", [""])[0], self._session["csrf"]):
                    self._send(403, _page("Forbidden", "<h1>Invalid form token</h1>"))
                    return
                if path == "/sign-out":
                    auth.sign_out(self._session["token"])
                    self._session = None
                    self._send(303, "", "/sign-in",
                               f"{COOKIE_NAME}=; Path=/; Secure; HttpOnly; SameSite=Lax; Max-Age=0")
                    return
            version = fields.get("version", [None])[0]
            try:
                if path == "/boards":
                    board = service.create_board(fields.get("name", [""])[0])
                    location = "/boards/" + quote(board["id"])
                elif path.startswith("/boards/") and path.endswith("/archive"):
                    board_id = path.removeprefix("/boards/").removesuffix("/archive")
                    service.archive_board(board_id, expected_version=version)
                    location = "/boards/archived"
                elif path.startswith("/boards/") and path.endswith("/restore"):
                    board_id = path.removeprefix("/boards/").removesuffix("/restore")
                    service.restore_board(board_id, expected_version=version)
                    location = "/boards/" + quote(board_id)
                elif path.startswith("/boards/"):
                    board_id = path.removeprefix("/boards/")
                    try:
                        priority = int(fields.get("priority", [""])[0])
                    except ValueError as error:
                        raise ValueError("Board priority must be an integer from 1 to 5") from error
                    service.update_board(
                        board_id, name=fields.get("name", [""])[0], priority=priority,
                        expected_version=version,
                    )
                    location = "/boards/" + quote(board_id)
                elif path == "/tasks":
                    board_id = fields.get("board_id", [""])[0]
                    parent_id = fields.get("parent_id", [""])[0] or None
                    task = service.create_task(board_id, fields.get("title", [""])[0],
                                               parent_id=parent_id)
                    location = "/tasks/" + quote(task["id"]) if parent_id else "/boards/" + quote(board_id)
                elif path.startswith("/tasks/") and path.endswith("/status"):
                    task_id = path.removeprefix("/tasks/").removesuffix("/status")
                    service.set_task_status(task_id, fields.get("status", [""])[0],
                                            expected_version=version)
                    location = "/tasks/" + quote(task_id)
                elif path.startswith("/tasks/") and path.endswith("/archive"):
                    task_id = path.removeprefix("/tasks/").removesuffix("/archive")
                    service.archive_task(task_id, expected_version=version)
                    location = "/tasks/" + quote(task_id)
                elif path.startswith("/tasks/") and path.endswith("/restore"):
                    task_id = path.removeprefix("/tasks/").removesuffix("/restore")
                    service.restore_task(task_id, expected_version=version)
                    location = "/tasks/" + quote(task_id)
                elif path.startswith("/tasks/") and path.endswith("/move"):
                    task_id = path.removeprefix("/tasks/").removesuffix("/move")
                    service.move_task_tree(task_id, fields.get("destination_board_id", [""])[0],
                                           expected_version=version)
                    location = "/tasks/" + quote(task_id)
                elif path.startswith("/tasks/") and path.endswith("/dependencies/remove"):
                    task_id = path.removeprefix("/tasks/").removesuffix("/dependencies/remove")
                    service.remove_dependency(task_id, fields.get("dependency_id", [""])[0],
                                              expected_version=version)
                    location = "/tasks/" + quote(task_id)
                elif path.startswith("/tasks/") and path.endswith("/dependencies"):
                    task_id = path.removeprefix("/tasks/").removesuffix("/dependencies")
                    service.add_dependency(task_id, fields.get("dependency_id", [""])[0],
                                           expected_version=version)
                    location = "/tasks/" + quote(task_id)
                elif path.startswith("/tasks/"):
                    task_id = path.removeprefix("/tasks/")
                    try:
                        priority = int(fields.get("priority", [""])[0])
                    except ValueError as error:
                        raise ValueError("Task priority must be an integer from 1 to 5") from error
                    service.update_task(
                        task_id,
                        title=fields.get("title", [""])[0],
                        notes=fields.get("notes", [""])[0],
                        priority=priority,
                        due_date=fields.get("due_date", [""])[0] or None,
                        expected_version=version,
                    )
                    location = "/tasks/" + quote(task_id)
                else:
                    self._send(404, _page("Not found", "<h1>Not found</h1>"))
                    return
            except ConflictError:
                if path.startswith("/tasks/"):
                    task_id = path.removeprefix("/tasks/").split("/", 1)[0]
                    current = service.get_task(task_id)
                    draft = {key: fields.get(key, [""])[0]
                             for key in ("title", "notes", "priority", "due_date")}
                    current_details = (
                        f'<h2>Current record</h2><p>Title: {html.escape(current["title"])}</p>'
                        f'<p>Status: {html.escape(current["status"])}</p>'
                        f'<p>Board: {html.escape(service.get_board(current["board_id"])["name"])}</p>'
                        f'<p>Dependencies: {html.escape(", ".join(current["dependencies"]))}</p>'
                        f'<p>Archived: {current["archived"]}</p>'
                        f'<p>Priority: {current["priority"]}</p>'
                        f'<p>Due date: {html.escape(current["due_date"] or "none")}</p>'
                        f'<h3>Notes</h3><pre>{html.escape(current["notes"])}</pre>'
                    )
                    current_version = service.record_version("tasks", task_id)
                    if path == f"/tasks/{task_id}":
                        retry = _task_edit_form(task_id, draft, current_version)
                    else:
                        attempted = {key: values[0] for key, values in fields.items()
                                     if key != "version"}
                        retry = (f'<p>Attempted change: {html.escape(str(attempted))}</p>'
                                 + _retry_action_form(path, "Apply my change", attempted,
                                                      current_version))
                else:
                    board_id = path.removeprefix("/boards/").split("/", 1)[0]
                    current = service.get_board(board_id)
                    draft = {key: fields.get(key, [""])[0] for key in ("name", "priority")}
                    current_details = (
                        f'<h2>Current record</h2><p>Name: {html.escape(current["name"])}</p>'
                        f'<p>Priority: {current["priority"]}</p>'
                    )
                    current_version = service.record_version("boards", board_id)
                    if path == f"/boards/{board_id}":
                        retry = _board_edit_form(board_id, draft, current_version)
                    else:
                        attempted = {key: values[0] for key, values in fields.items()
                                     if key != "version"}
                        retry = (f'<p>Attempted change: {html.escape(str(attempted))}</p>'
                                 + _retry_action_form(path, "Apply my change", attempted,
                                                      current_version))
                content = ('<h1>Save conflict</h1><p>The record changed while you were editing. '
                           'Compare your unsaved values below with the current record. '
                           'Edit your values and save again to apply them.</p>'
                           + current_details + '<h2>Your unsaved values</h2>' + retry)
                self._send(409, _page("Save conflict", content))
                return
            except (ValueError, KeyError) as error:
                self._send(400, _page("Invalid request", f"<h1>{html.escape(str(error))}</h1>"))
                return
            self.send_response(303)
            self.send_header("Location", location)
            self.send_header("Content-Length", "0")
            self.end_headers()

        def log_message(self, _format, *_arguments):
            pass

    return Handler


def _port(value):
    try:
        port = int(value)
    except ValueError:
        raise argparse.ArgumentTypeError("Port must be an integer between 0 and 65535") from None
    if not 0 <= port <= 65535:
        raise argparse.ArgumentTypeError("Port must be between 0 and 65535")
    return port


def main():
    parser = argparse.ArgumentParser(description="Run the local crapboard web service")
    parser.add_argument("--data-dir", default=os.environ.get("CRAPBOARD_DATA_DIR"))
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--auth-secret-file", default=os.environ.get("CRAPBOARD_AUTH_SECRET_FILE"))
    parser.add_argument("--allowed-origin", action="append",
                        default=[origin for origin in
                                 (part.strip() for part in
                                  os.environ.get("CRAPBOARD_ALLOWED_ORIGINS", "").split(","))
                                 if origin])
    parser.add_argument("--port", type=_port, default=os.environ.get("CRAPBOARD_PORT", "8000"),
                        help="Listen port (default: CRAPBOARD_PORT or 8000; 0 selects a free port)")
    args = parser.parse_args()
    if not args.data_dir:
        parser.error("Set --data-dir or CRAPBOARD_DATA_DIR")
    try:
        loopback = args.host == "localhost" or ipaddress.ip_address(args.host).is_loopback
    except ValueError:
        loopback = False
    if not loopback and not args.auth_secret_file:
        parser.error("A network listener requires --auth-secret-file")
    if args.auth_secret_file and not args.allowed_origin:
        parser.error("Authentication requires --allowed-origin")
    service = Crapboard(args.data_dir)
    try:
        auth = (BrowserAuth(service.data_dir, args.auth_secret_file, args.allowed_origin)
                if args.auth_secret_file else None)
    except (OSError, ValueError) as error:
        parser.error(str(error))
    server = ThreadingHTTPServer((args.host, args.port), make_handler(service, auth))
    if auth is None:
        print(f"crapboard running at http://{args.host}:{server.server_port}", flush=True)
    else:
        print(f"crapboard listening on {args.host}:{server.server_port}; "
              f"browser origins: {', '.join(sorted(auth.origins))}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
