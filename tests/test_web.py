import tempfile
import unittest
from io import BytesIO
from pathlib import Path
from urllib.parse import urlencode

from taskboards.service import TaskBoards
from taskboards.web import make_handler


class BrowserFlowTests(unittest.TestCase):
    def test_owner_edits_task_details_and_clears_due_date_in_browser(self):
        with tempfile.TemporaryDirectory() as directory:
            service = TaskBoards(directory)
            board = service.create_board("Home")
            task = service.create_task(board["id"], "Fix sink")
            path = f"/tasks/{task['id']}"
            board_page = self.request(service, "GET", f"/boards/{board['id']}")
            self.assertIn(path, board_page)
            form = self.request(service, "GET", path)
            self.assertIn('name="notes"', form)
            self.assertIn('name="due_date"', form)

            self.request(service, "POST", path, {
                "title": "Repair sink", "notes": "Call plumber\n**Urgent**",
                "priority": "5", "due_date": "2026-10-31",
            })
            self.assertEqual(self.last_status, 303)
            self.assertIn("Repair sink", self.request(service, "GET", path))
            self.assertEqual(TaskBoards(directory).get_task(task["id"])["due_date"], "2026-10-31")

            self.request(service, "POST", path, {
                "title": "Repair sink", "notes": "Call plumber\n**Urgent**",
                "priority": "5", "due_date": "",
            })
            self.assertEqual(self.last_status, 303)
            cleared = TaskBoards(directory).get_task(task["id"])
            self.assertIsNone(cleared["due_date"])
            self.assertEqual(cleared["notes"], "Call plumber\n**Urgent**")

            error = self.request(service, "POST", path, {
                "title": "Wrong", "notes": "Wrong", "priority": "9", "due_date": "",
            })
            self.assertEqual(self.last_status, 400)
            self.assertIn("priority", error)
            self.assertEqual(TaskBoards(directory).get_task(task["id"]), cleared)

            error = self.request(service, "POST", path, {
                "title": "Wrong", "notes": "Wrong", "priority": "2", "due_date": "2026-02-30",
            })
            self.assertEqual(self.last_status, 400)
            self.assertIn("due date", error)
            self.assertEqual(TaskBoards(directory).get_task(task["id"]), cleared)

    def request(self, service, method, path, fields=None):
        handler = object.__new__(make_handler(service))
        body = urlencode(fields or {}).encode()
        handler.path = path
        handler.headers = {"Content-Length": str(len(body))}
        handler.rfile = BytesIO(body)
        handler.wfile = BytesIO()
        handler.send_response = lambda status: setattr(self, "last_status", status)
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

    def test_owner_edits_board_name_and_priority_in_browser(self):
        with tempfile.TemporaryDirectory() as directory:
            service = TaskBoards(directory)
            board = service.create_board("Home")
            task = service.create_task(board["id"], "Fix sink")
            board_path = f"/boards/{board['id']}"

            form = self.request(service, "GET", board_path)
            self.assertIn('name="priority"', form)
            self.assertIn('name="name"', form)
            self.request(
                service, "POST", board_path,
                {"name": "House", "priority": "5"},
            )
            self.assertEqual(self.last_status, 303)
            self.assertIn("House", self.request(service, "GET", "/"))
            detail = self.request(service, "GET", board_path)
            self.assertIn("House", detail)
            self.assertIn("Priority: 5", detail)
            self.assertIn("Fix sink", detail)
            self.assertEqual(service.get_task(task["id"])["board_id"], board["id"])

            error = self.request(
                service, "POST", board_path,
                {"name": "Wrong", "priority": "9"},
            )
            self.assertEqual(self.last_status, 400)
            self.assertIn("priority", error)
            restarted = TaskBoards(directory)
            self.assertEqual(restarted.get_board(board["id"])["name"], "House")
            self.assertEqual(restarted.get_board(board["id"])["priority"], 5)
