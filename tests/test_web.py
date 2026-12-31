import tempfile
import unittest
import re
import os
from io import BytesIO
from pathlib import Path
from unittest.mock import patch
from urllib.parse import urlencode

from crapboard.service import Crapboard
from crapboard.web import main, make_handler


class ServerStartupTests(unittest.TestCase):
    def start_server(self, arguments=(), environment=None):
        with patch.dict(os.environ, environment or {}, clear=True), \
                patch("sys.argv", ["crapboard.web", "--data-dir", "/unused", *arguments]), \
                patch("crapboard.web.Crapboard"), \
                patch("crapboard.web.ThreadingHTTPServer") as server, \
                patch("builtins.print"):
            main()
            server.return_value.serve_forever.assert_called_once_with()
            server.return_value.server_close.assert_called_once_with()
            return server.call_args.args[0]

    def test_default_port_is_8000(self):
        self.assertEqual(self.start_server(), ("127.0.0.1", 8000))

    def test_environment_configures_port(self):
        self.assertEqual(self.start_server(environment={"CRAPBOARD_PORT": "8001"}),
                         ("127.0.0.1", 8001))

    def test_environment_configures_data_directory(self):
        with patch.dict(os.environ, {"CRAPBOARD_DATA_DIR": "/existing-data"}, clear=True), \
                patch("sys.argv", ["crapboard.web"]), \
                patch("crapboard.web.Crapboard") as service, \
                patch("crapboard.web.ThreadingHTTPServer"), \
                patch("builtins.print"):
            main()
            service.assert_called_once_with("/existing-data")

    def test_command_line_port_overrides_environment(self):
        self.assertEqual(self.start_server(["--port", "8002"], {"CRAPBOARD_PORT": "invalid"}),
                         ("127.0.0.1", 8002))

    def test_zero_selects_a_free_port(self):
        self.assertEqual(self.start_server(["--port", "0"]), ("127.0.0.1", 0))

    def test_invalid_ports_are_rejected_before_server_starts(self):
        for value in ("invalid", "-1", "65536"):
            for arguments, environment in ((["--port", value], {}),
                                           ([], {"CRAPBOARD_PORT": value})):
                with self.subTest(value=value, arguments=arguments), \
                        patch.dict(os.environ, environment, clear=True), \
                        patch("sys.argv", ["crapboard.web", "--data-dir", "/unused", *arguments]), \
                        patch("crapboard.web.Crapboard") as service, \
                        patch("crapboard.web.ThreadingHTTPServer") as server, \
                        patch("sys.stderr"):
                    with self.assertRaises(SystemExit) as error:
                        main()
                    self.assertEqual(error.exception.code, 2)
                    service.assert_not_called()
                    server.assert_not_called()


class BrowserFlowTests(unittest.TestCase):
    def test_stale_status_change_shows_attempt_and_current_record_for_retry(self):
        with tempfile.TemporaryDirectory() as directory:
            service = Crapboard(directory)
            board = service.create_board("Home")
            task = service.create_task(board["id"], "Fix sink")
            path = f"/tasks/{task['id']}"
            page = self.request(service, "GET", path)
            status_form = page.split(f'action="{path}/status"', 1)[1].split("</form>", 1)[0]
            version = re.search(r'name="version" value="([^"]+)"', status_form).group(1)
            service.update_task(task["id"], title="Repair sink")

            conflict = self.request(service, "POST", path + "/status",
                                    {"version": version, "status": "Doing"})
            self.assertEqual(self.last_status, 409)
            self.assertIn("Repair sink", conflict)
            self.assertIn("Doing", conflict)
            self.assertIn("To Do", conflict)
            self.assertEqual(service.get_task(task["id"])["status"], "To Do")
            current_version = service.record_version("tasks", task["id"])
            self.assertIn(f'value="{current_version}"', conflict)
            self.request(service, "POST", path + "/status",
                         {"version": current_version, "status": "Doing"})
            self.assertEqual(self.last_status, 303)
            self.assertEqual(service.get_task(task["id"])["status"], "Doing")

    def test_stale_task_form_preserves_both_edits_and_can_retry(self):
        with tempfile.TemporaryDirectory() as directory:
            service = Crapboard(directory)
            board = service.create_board("Home")
            task = service.create_task(board["id"], "Fix sink")
            path = f"/tasks/{task['id']}"
            form = self.request(service, "GET", path)
            version = re.search(r'name="version" value="([^"]+)"', form).group(1)
            record_path = Path(directory) / "tasks" / f"{task['id']}.md"
            record_path.write_text(record_path.read_text().replace('title: "Fix sink"',
                                                              'title: "Repair sink"'))

            conflict = self.request(service, "POST", path, {
                "version": version, "title": "Call plumber", "notes": "My draft",
                "priority": "5", "due_date": "2026-10-31",
            })
            self.assertEqual(self.last_status, 409)
            self.assertIn("Call plumber", conflict)
            self.assertIn("My draft", conflict)
            self.assertIn("Repair sink", conflict)
            self.assertEqual(service.get_task(task["id"])["title"], "Repair sink")
            self.assertNotIn("My draft", record_path.read_text())

            current_version = re.search(r'name="version" value="([^"]+)"', conflict).group(1)
            self.request(service, "POST", path, {
                "version": current_version, "title": "Call plumber", "notes": "My draft",
                "priority": "5", "due_date": "2026-10-31",
            })
            self.assertEqual(self.last_status, 303)
            self.assertEqual(service.get_task(task["id"])["title"], "Call plumber")

    def test_stale_board_form_preserves_newer_record(self):
        with tempfile.TemporaryDirectory() as directory:
            service = Crapboard(directory)
            board = service.create_board("Home")
            path = f"/boards/{board['id']}"
            form = self.request(service, "GET", path)
            version = re.search(r'name="version" value="([^"]+)"', form).group(1)
            service.update_board(board["id"], name="House")
            conflict = self.request(service, "POST", path, {
                "version": version, "name": "Homestead", "priority": "5",
            })
            self.assertEqual(self.last_status, 409)
            self.assertIn("Homestead", conflict)
            self.assertIn("House", conflict)
            self.assertEqual(service.get_board(board["id"])["name"], "House")

    def test_browser_shows_direct_edits_and_reports_invalid_records_with_the_board_usable(self):
        with tempfile.TemporaryDirectory() as directory:
            service = Crapboard(directory)
            board = service.create_board("Home")
            task = service.create_task(board["id"], "Fix sink")
            path = Path(directory) / "tasks" / f"{task['id']}.md"
            path.write_text(path.read_text().replace('title: "Fix sink"',
                                                      'title: "Repair sink"'))
            self.assertIn("Repair sink", self.request(service, "GET", f"/boards/{board['id']}"))
            path.write_text(path.read_text().replace('priority: 3', 'priority: 9'))
            service.create_task(board["id"], "Call plumber")
            for page_path in ("/", "/what-next", f"/boards/{board['id']}",
                              f"/boards/{board['id']}/review"):
                page = self.request(service, "GET", page_path)
                self.assertEqual(self.last_status, 200)
                self.assertIn('<a href="/invalid-records">1 invalid record</a>', page)
            self.assertIn("Call plumber", page)
            report = self.request(service, "GET", "/invalid-records")
            self.assertEqual(self.last_status, 200)
            self.assertIn(f"tasks/{task['id']}.md", report)
            self.assertIn("priority must be an integer from 1 to 5", report)
            error = self.request(service, "GET", f"/tasks/{task['id']}")
            self.assertEqual(self.last_status, 400)
            self.assertIn("priority must be an integer from 1 to 5", error)

            path.write_text(path.read_text().replace('priority: 9', 'priority: 3'))
            self.assertNotIn("/invalid-records", self.request(service, "GET", "/"))
            self.assertIn("No invalid records", self.request(service, "GET", "/invalid-records"))

    def test_text_that_cannot_be_encoded_does_not_break_the_page(self):
        with tempfile.TemporaryDirectory() as directory:
            service = Crapboard(directory)
            service.create_board("Half an emoji \ud83d")
            service.create_board("Home")
            page = self.request(service, "GET", "/")
            self.assertEqual(self.last_status, 200)
            self.assertIn("Home", page)

    def test_invalid_record_report_escapes_file_names(self):
        with tempfile.TemporaryDirectory() as directory:
            service = Crapboard(directory)
            (Path(directory) / "tasks" / "<b>x.md").write_text("broken")
            report = self.request(service, "GET", "/invalid-records")
            self.assertIn("tasks/&lt;b&gt;x.md", report)
            self.assertNotIn("<b>x", report)

    def test_owner_reviews_all_unfinished_board_work_with_blocker_explanations(self):
        with tempfile.TemporaryDirectory() as directory:
            service = Crapboard(directory)
            home = service.create_board("Home")
            work = service.create_board("Work")
            parent = service.create_task(home["id"], "Renovate")
            child = service.create_task(home["id"], "Paint", parent_id=parent["id"])
            prerequisite = service.create_task(work["id"], "Order paint")
            service.add_dependency(child["id"], prerequisite["id"])
            done = service.create_task(home["id"], "Paid bill")
            service.set_task_status(done["id"], "Done")
            review_path = f'/boards/{home["id"]}/review'

            board_page = self.request(service, "GET", f'/boards/{home["id"]}')
            self.assertIn(f'href="{review_path}"', board_page)
            review = self.request(service, "GET", review_path)
            self.assertEqual(self.last_status, 200)
            self.assertIn("Renovate", review)
            self.assertIn("Paint", review)
            self.assertIn("Order paint", review)
            self.assertIn("Unfinished subtasks", review)
            self.assertIn("Unfinished dependencies", review)
            self.assertNotIn("Paid bill", review)
            service.archive_board(home["id"])
            self.assertNotIn("Renovate", self.request(service, "GET", review_path))

    def test_owner_opens_ranked_what_next_across_and_within_boards(self):
        with tempfile.TemporaryDirectory() as directory:
            service = Crapboard(directory)
            home = service.create_board("Home")
            work = service.create_board("Work")
            home_task = service.create_task(home["id"], "Repair sink")
            work_task = service.create_task(work["id"], "Send report")
            service.update_task(home_task["id"], priority=5)
            service.update_task(work_task["id"], priority=1)

            self.assertIn('href="/what-next"', self.request(service, "GET", "/"))
            all_work = self.request(service, "GET", "/what-next")
            self.assertEqual(self.last_status, 200)
            self.assertLess(all_work.index("Repair sink"), all_work.index("Send report"))
            self.assertIn("Board priority", all_work)
            self.assertIn("Task priority", all_work)
            self.assertIn("Due date", all_work)
            self.assertIn("Score: 11", all_work)
            filtered = self.request(service, "GET", f"/what-next?board_id={work['id']}")
            self.assertIn("Send report", filtered)
            self.assertNotIn("Repair sink", filtered)
            self.assertIn(f'href="/what-next?board_id={home["id"]}"',
                          self.request(service, "GET", f"/boards/{home['id']}"))

    def test_owner_archives_board_and_finds_it_for_restoration(self):
        with tempfile.TemporaryDirectory() as directory:
            service = Crapboard(directory)
            board = service.create_board("Home")
            task = service.create_task(board["id"], "Repair sink")
            board_path = f"/boards/{board['id']}"
            self.assertIn("Archive board", self.request(service, "GET", board_path))

            self.request(service, "POST", board_path + "/archive")
            self.assertEqual(self.last_status, 303)
            self.assertNotIn("Home</a>", self.request(service, "GET", "/"))
            archived = self.request(service, "GET", "/boards/archived")
            self.assertIn("Home", archived)
            self.assertIn(board_path, archived)
            self.assertIn("Restore board", self.request(service, "GET", board_path))
            self.assertNotIn("Repair sink", self.request(service, "GET", board_path))

            self.request(service, "POST", board_path + "/restore")
            self.assertEqual(self.last_status, 303)
            self.assertIn("Home</a>", self.request(service, "GET", "/"))
            self.assertIn("Repair sink", self.request(service, "GET", board_path))
            self.assertEqual(Crapboard(directory).get_task(task["id"])["status"], "To Do")

    def test_owner_archives_and_restores_task_in_browser(self):
        with tempfile.TemporaryDirectory() as directory:
            service = Crapboard(directory)
            board = service.create_board("Home")
            task = service.create_task(board["id"], "Repair sink")
            task_path = f"/tasks/{task['id']}"
            board_path = f"/boards/{board['id']}"
            self.assertIn("Archive task", self.request(service, "GET", task_path))
            self.request(service, "POST", task_path + "/archive")
            self.assertEqual(self.last_status, 303)
            board_page = self.request(service, "GET", board_path)
            self.assertNotIn("Repair sink", board_page.split("Task hierarchy")[0])
            self.assertIn("Archived tasks", board_page)
            self.assertIn(task_path, board_page)
            self.assertIn("Restore task", self.request(service, "GET", task_path))
            self.request(service, "POST", task_path + "/restore")
            self.assertEqual(self.last_status, 303)
            self.assertIn("Repair sink", self.request(service, "GET", board_path).split(
                "Task hierarchy")[0])

    def test_owner_manages_cross_board_dependencies_and_sees_blockers(self):
        with tempfile.TemporaryDirectory() as directory:
            service = Crapboard(directory)
            home = service.create_board("Home")
            work = service.create_board("Work")
            prerequisite = service.create_task(home["id"], "Repair sink")
            dependent = service.create_task(work["id"], "Host dinner")
            path = f"/tasks/{dependent['id']}"
            self.assertIn(prerequisite["id"], self.request(service, "GET", path))
            self.request(service, "POST", path + "/dependencies",
                         {"dependency_id": prerequisite["id"]})
            self.assertEqual(self.last_status, 303)
            page = self.request(service, "GET", path)
            self.assertIn("Blocked by", page)
            self.assertIn("Repair sink", page)
            self.assertIn('name="dependency_id"', page)
            error = self.request(service, "POST", path + "/status", {"status": "Doing"})
            self.assertEqual(self.last_status, 400)
            self.assertIn("unfinished dependency", error)
            cycle = self.request(service, "POST",
                                 f"/tasks/{prerequisite['id']}/dependencies",
                                 {"dependency_id": dependent["id"]})
            self.assertEqual(self.last_status, 400)
            self.assertIn("cycle", cycle)
            self.request(service, "POST", path + "/dependencies/remove",
                         {"dependency_id": prerequisite["id"]})
            self.assertEqual(self.last_status, 303)
            self.assertNotIn("Blocked by", self.request(service, "GET", path))

    def test_owner_moves_task_tree_between_boards_in_browser(self):
        with tempfile.TemporaryDirectory() as directory:
            service = Crapboard(directory)
            home = service.create_board("Home")
            work = service.create_board("Work")
            parent = service.create_task(home["id"], "Renovate")
            child = service.create_task(home["id"], "Paint", parent_id=parent["id"])
            grandchild = service.create_task(home["id"], "Prime", parent_id=child["id"])

            form = self.request(service, "GET", f"/tasks/{parent['id']}")
            self.assertIn('name="destination_board_id"', form)
            self.assertIn(f'value="{work["id"]}"', form)
            self.request(service, "POST", f"/tasks/{parent['id']}/move",
                         {"destination_board_id": work["id"]})
            self.assertEqual(self.last_status, 303)
            destination = self.request(service, "GET", f"/boards/{work['id']}")
            hierarchy = destination.split("Task hierarchy", 1)[1]
            self.assertLess(hierarchy.index("Renovate"), hierarchy.index("Paint"))
            self.assertLess(hierarchy.index("Paint"), hierarchy.index("Prime"))
            self.assertNotIn("Renovate", self.request(service, "GET", f"/boards/{home['id']}"))
            self.assertEqual(Crapboard(directory).get_task(grandchild["id"])["board_id"],
                             work["id"])

    def test_owner_creates_nested_subtasks_and_sees_hierarchy(self):
        with tempfile.TemporaryDirectory() as directory:
            service = Crapboard(directory)
            board = service.create_board("Home")
            parent = service.create_task(board["id"], "Renovate")
            parent_page = self.request(service, "GET", f"/tasks/{parent['id']}")
            self.assertIn('name="parent_id"', parent_page)
            self.request(service, "POST", "/tasks", {
                "board_id": board["id"], "parent_id": parent["id"], "title": "Paint",
            })
            child = next(task for task in service.list_tasks(board["id"])
                         if task["parent_id"] == parent["id"])
            self.assertEqual(self.last_status, 303)
            self.request(service, "POST", "/tasks", {
                "board_id": board["id"], "parent_id": child["id"], "title": "Prime",
            })
            board_page = self.request(service, "GET", f"/boards/{board['id']}")
            self.assertIn("Task hierarchy", board_page)
            self.assertLess(board_page.index("Renovate", board_page.index("Task hierarchy")),
                            board_page.index("Paint", board_page.index("Task hierarchy")))
            self.assertIn("Prime", self.request(service, "GET", f"/tasks/{child['id']}"))
            error = self.request(service, "POST", f"/tasks/{parent['id']}/status",
                                 {"status": "Done"})
            self.assertEqual(self.last_status, 400)
            self.assertIn("unfinished", error)

    def test_owner_creates_board_and_task_then_changes_status_in_browser(self):
        with tempfile.TemporaryDirectory() as directory:
            service = Crapboard(directory)
            self.request(service, "POST", "/boards", {"name": "Home"})
            board_id = service.list_boards()[0]["id"]
            self.request(service, "POST", "/tasks", {"board_id": board_id, "title": "Fix sink"})
            task_id = service.list_tasks(board_id)[0]["id"]
            board_path = f"/boards/{board_id}"
            page = self.request(service, "GET", board_path)
            for label in ("To Do", "Doing", "Done"):
                self.assertIn(f">{label}</h2>", page)
            self.assertIn("Fix sink", page.split(">To Do</h2>")[1].split(">Doing</h2>")[0])

            task_page = self.request(service, "GET", f"/tasks/{task_id}")
            self.assertIn('name="status"', task_page)
            self.request(service, "POST", f"/tasks/{task_id}/status", {"status": "Doing"})
            self.assertEqual(self.last_status, 303)
            page = self.request(service, "GET", board_path)
            self.assertIn("Fix sink", page.split(">Doing</h2>")[1].split(">Done</h2>")[0])
            self.assertEqual(Crapboard(directory).get_task(task_id)["status"], "Doing")

            error = self.request(service, "POST", f"/tasks/{task_id}/status", {"status": "Other"})
            self.assertEqual(self.last_status, 400)
            self.assertIn("status", error)
            self.assertEqual(Crapboard(directory).get_task(task_id)["status"], "Doing")

    def test_owner_edits_task_details_and_clears_due_date_in_browser(self):
        with tempfile.TemporaryDirectory() as directory:
            service = Crapboard(directory)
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
            self.assertEqual(Crapboard(directory).get_task(task["id"])["due_date"], "2026-10-31")

            self.request(service, "POST", path, {
                "title": "Repair sink", "notes": "Call plumber\n**Urgent**",
                "priority": "5", "due_date": "",
            })
            self.assertEqual(self.last_status, 303)
            cleared = Crapboard(directory).get_task(task["id"])
            self.assertIsNone(cleared["due_date"])
            self.assertEqual(cleared["notes"], "Call plumber\n**Urgent**")

            error = self.request(service, "POST", path, {
                "title": "Wrong", "notes": "Wrong", "priority": "9", "due_date": "",
            })
            self.assertEqual(self.last_status, 400)
            self.assertIn("priority", error)
            self.assertEqual(Crapboard(directory).get_task(task["id"]), cleared)

            error = self.request(service, "POST", path, {
                "title": "Wrong", "notes": "Wrong", "priority": "2", "due_date": "2026-02-30",
            })
            self.assertEqual(self.last_status, 400)
            self.assertIn("due date", error)
            self.assertEqual(Crapboard(directory).get_task(task["id"]), cleared)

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
            service = Crapboard(Path(directory))
            self.request(service, "POST", "/boards", {"name": "Home"})
            page = self.request(service, "GET", "/")
            self.assertIn("Home", page)
            self.assertIn("<title>Boards · crapboard</title>", page)
            self.assertIn('<a href="/">crapboard</a>', page)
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
            service = Crapboard(directory)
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
            restarted = Crapboard(directory)
            self.assertEqual(restarted.get_board(board["id"])["name"], "House")
            self.assertEqual(restarted.get_board(board["id"])["priority"], 5)
