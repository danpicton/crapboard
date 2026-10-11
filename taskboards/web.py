"""Small local browser interface for board and task capture."""

import argparse
import html
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, quote, urlparse

from .service import TaskBoards


def _page(title, content):
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<title>{html.escape(title)} · Task boards</title>
<style>body{{font:1rem system-ui,sans-serif;max-width:52rem;margin:2rem auto;padding:0 1rem;color:#243041}}
a{{color:#174a85}}form{{display:flex;gap:.5rem;margin:1rem 0}}input,button{{font:inherit;padding:.5rem}}
input{{flex:1}}button{{background:#174a85;color:white;border:0;border-radius:.3rem;cursor:pointer}}
li{{padding:.4rem 0}}.card{{border:1px solid #d7dce3;border-radius:.5rem;padding:1rem;margin:1rem 0}}
</style></head><body><header><a href="/">Task boards</a></header>{content}</body></html>"""


def make_handler(service):
    class Handler(BaseHTTPRequestHandler):
        def _send(self, status, body, location=None):
            encoded = body.encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(encoded)))
            if location:
                self.send_header("Location", location)
            self.end_headers()
            self.wfile.write(encoded)

        def do_GET(self):
            path = urlparse(self.path).path
            if path == "/":
                boards = service.list_boards()
                items = "".join(
                    f'<li><a href="/boards/{quote(board["id"])}">'
                    f'{html.escape(board["name"])}</a> '
                    f'<small>Priority: {board["priority"]}</small></li>'
                    for board in boards
                )
                content = (
                    "<h1>Boards</h1><ul>" + items + "</ul>"
                    '<form method="post" action="/boards">'
                    '<input name="name" aria-label="Board name" required placeholder="New board name">'
                    '<button>Create board</button></form>'
                )
                self._send(200, _page("Boards", content))
                return
            if path.startswith("/boards/"):
                board_id = path.removeprefix("/boards/")
                try:
                    board = service.get_board(board_id)
                    tasks = service.list_tasks(board_id)
                except KeyError:
                    self._send(404, _page("Not found", "<h1>Board not found</h1>"))
                    return
                items = "".join(
                    f'<li>{html.escape(task["title"])} '
                    f'<small>({html.escape(task["status"])})</small></li>'
                    for task in tasks
                )
                content = (
                    f'<h1>{html.escape(board["name"])}</h1>'
                    f'<p>Priority: {board["priority"]}</p>'
                    f'<form method="post" action="/boards/{quote(board_id)}">'
                    f'<input name="name" aria-label="Board name" required '
                    f'value="{html.escape(board["name"], quote=True)}">'
                    f'<input name="priority" aria-label="Board priority" type="number" '
                    f'min="1" max="5" required value="{board["priority"]}">'
                    '<button>Save board</button></form>'
                    f'<h2>Tasks</h2><ul>{items}</ul>'
                    '<form method="post" action="/tasks">'
                    f'<input type="hidden" name="board_id" value="{html.escape(board_id)}">'
                    '<input name="title" aria-label="Task title" required placeholder="New task title">'
                    '<button>Create task</button></form>'
                )
                self._send(200, _page(board["name"], content))
                return
            self._send(404, _page("Not found", "<h1>Not found</h1>"))

        def do_POST(self):
            length = int(self.headers.get("Content-Length", "0"))
            if length > 8192:
                self._send(413, _page("Too large", "<h1>Request too large</h1>"))
                return
            fields = parse_qs(self.rfile.read(length).decode("utf-8"))
            path = urlparse(self.path).path
            try:
                if path == "/boards":
                    board = service.create_board(fields.get("name", [""])[0])
                    location = "/boards/" + quote(board["id"])
                elif path.startswith("/boards/"):
                    board_id = path.removeprefix("/boards/")
                    try:
                        priority = int(fields.get("priority", [""])[0])
                    except ValueError as error:
                        raise ValueError("Board priority must be an integer from 1 to 5") from error
                    service.update_board(
                        board_id, name=fields.get("name", [""])[0], priority=priority
                    )
                    location = "/boards/" + quote(board_id)
                elif path == "/tasks":
                    board_id = fields.get("board_id", [""])[0]
                    service.create_task(board_id, fields.get("title", [""])[0])
                    location = "/boards/" + quote(board_id)
                else:
                    self._send(404, _page("Not found", "<h1>Not found</h1>"))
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


def main():
    parser = argparse.ArgumentParser(description="Run the local task boards service")
    parser.add_argument("--data-dir", default=os.environ.get("TASKBOARDS_DATA_DIR"))
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()
    if not args.data_dir:
        parser.error("Set --data-dir or TASKBOARDS_DATA_DIR")
    service = TaskBoards(args.data_dir)
    server = ThreadingHTTPServer((args.host, args.port), make_handler(service))
    print(f"Task boards running at http://{args.host}:{server.server_port}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
