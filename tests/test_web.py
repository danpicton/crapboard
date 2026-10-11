import tempfile
import unittest
from io import BytesIO
from pathlib import Path
from urllib.parse import urlencode

from taskboards.service import TaskBoards
from taskboards.web import make_handler


class BrowserFlowTests(unittest.TestCase):
    def request(self, service, method, path, fields=None):
        handler = object.__new__(make_handler(service))
        body = urlencode(fields or {}).encode()
        handler.path = path
        handler.headers = {"Content-Length": str(len(body))}
        handler.rfile = BytesIO(body)
        handler.wfile = BytesIO()
        handler.send_response = lambda status: None
        handler.send_header = lambda name, value: None
        handler.end_headers = lambda: None
        getattr(handler, f"do_{method}")()
        return handler.wfile.getvalue().decode()

    def test_owner_creates_and_views_board_and_task(self):
        with tempfile.TemporaryDirectory() as directory:
            service = TaskBoards(Path(directory))
            self.request(service, "POST", "/boards", {"name": "Home"})
            self.assertIn("Home", self.request(service, "GET", "/"))
            board_id = service.list_boards()[0]["id"]
            self.request(
                service,
                "POST",
                "/tasks",
                {"board_id": board_id, "title": "Fix sink"},
            )
            self.assertIn("Fix sink", self.request(service, "GET", f"/boards/{board_id}"))
