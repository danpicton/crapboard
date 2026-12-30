import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from crapboard.service import Crapboard


class MCPReadContractTests(unittest.TestCase):
    def test_stdio_server_uses_environment_data_directory(self):
        with tempfile.TemporaryDirectory() as directory:
            Crapboard(directory).create_board("Home")
            messages = [{"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}},
                        {"jsonrpc": "2.0", "method": "notifications/initialized"},
                        {"jsonrpc": "2.0", "id": 2, "method": "tools/call",
                         "params": {"name": "list_boards", "arguments": {}}}]
            request = "".join(json.dumps(message) + "\n" for message in messages)
            process = subprocess.run([sys.executable, "-m", "crapboard.mcp"],
                                     env={**os.environ, "CRAPBOARD_DATA_DIR": directory},
                                     input=request, text=True, capture_output=True, timeout=10)
            self.assertEqual(process.returncode, 0, process.stderr)
            result = json.loads(process.stdout.splitlines()[-1])
            self.assertEqual(result["result"]["structuredContent"]["items"][0]["name"], "Home")

    def test_bulk_preview_requires_confirmation_and_rejects_stale_commit(self):
        with tempfile.TemporaryDirectory() as directory:
            service = Crapboard(directory)
            board = service.create_board("Home")
            first = service.create_task(board["id"], "First")
            second = service.create_task(board["id"], "Second")
            def call(name, arguments):
                return self.exchange(directory, [
                    {"id": 1, "method": "initialize", "params": {}},
                    {"id": 2, "method": "tools/call", "params": {
                        "name": name, "arguments": arguments}}])[2]["result"]
            operations = [
                {"action": "archive_task", "task_id": first["id"]},
                {"action": "update_task", "task_id": second["id"],
                 "changes": {"title": "Changed"}},
            ]
            preview = call("preview_changes", {"operations": operations})
            self.assertFalse(preview["isError"])
            proposal = preview["structuredContent"]
            self.assertEqual({item["after"]["id"] for item in proposal["changes"]},
                             {first["id"], second["id"]})
            self.assertFalse(Crapboard(directory).get_task(first["id"])["archived"])
            self.assertEqual(Crapboard(directory).get_task(second["id"])["title"], "Second")
            refused = call("commit_preview", {"preview_id": proposal["preview_id"],
                                               "confirm": False})
            self.assertTrue(refused["isError"])
            self.assertFalse(Crapboard(directory).get_task(first["id"])["archived"])
            applied = call("commit_preview", {"preview_id": proposal["preview_id"],
                                               "confirm": True})
            self.assertFalse(applied["isError"])
            self.assertTrue(Crapboard(directory).get_task(first["id"])["archived"])
            self.assertEqual(Crapboard(directory).get_task(second["id"])["title"], "Changed")

            stale = call("preview_changes", {"operations": [
                {"action": "archive_board", "board_id": board["id"]}]})
            self.assertFalse(stale["isError"])
            self.assertEqual({effect["id"] for effect in
                              stale["structuredContent"]["effects"]}, {second["id"]})
            Crapboard(directory).update_board(board["id"], name="Updated")
            rejected = call("commit_preview", {"preview_id": stale["structuredContent"]["preview_id"],
                                                "confirm": True})
            self.assertTrue(rejected["isError"])
            self.assertFalse(Crapboard(directory).get_board(board["id"])["archived"])
            missing = call("commit_preview", {"preview_id": "0" * 32, "confirm": True})
            self.assertTrue(missing["isError"])
            self.assertEqual(Crapboard(directory).get_board(board["id"])["name"], "Updated")

    def test_failed_bulk_write_restores_every_markdown_record(self):
        with tempfile.TemporaryDirectory() as directory:
            service = Crapboard(directory)
            board = service.create_board("Home")
            first = service.create_task(board["id"], "First")
            second = service.create_task(board["id"], "Second")
            proposal = service.preview_changes([
                {"action": "archive_task", "task_id": first["id"]},
                {"action": "archive_task", "task_id": second["id"]},
            ])
            before = {path.name: path.read_bytes()
                      for path in (Path(directory) / "tasks").glob("*.md")}
            original_replace = Path.replace
            writes = 0

            def fail_second_record(source, target):
                nonlocal writes
                if Path(target).suffix == ".md":
                    writes += 1
                    if writes == 2:
                        raise OSError("simulated write failure")
                return original_replace(source, target)

            with patch.object(Path, "replace", fail_second_record):
                with self.assertRaisesRegex(OSError, "simulated write failure"):
                    service.commit_preview(proposal["preview_id"], confirm=True)
            after = {path.name: path.read_bytes()
                     for path in (Path(directory) / "tasks").glob("*.md")}
            self.assertEqual(after, before)
            self.assertFalse(Crapboard(directory).get_task(first["id"])["archived"])
            self.assertFalse(Crapboard(directory).get_task(second["id"])["archived"])

    def test_mutations_create_update_and_reject_invalid_or_stale_changes(self):
        with tempfile.TemporaryDirectory() as directory:
            def exchange(calls):
                return self.exchange(directory, [{"id": 1, "method": "initialize", "params": {}},
                                                 *[{"id": number, "method": "tools/call",
                                                    "params": {"name": name, "arguments": arguments}}
                                                   for number, (name, arguments) in enumerate(calls, 2)]])

            created = exchange([("create_board", {"name": "Home"})])[2]["result"]
            self.assertFalse(created["isError"])
            board = created["structuredContent"]
            self.assertEqual(Crapboard(directory).get_board(board["id"])["name"], "Home")
            self.assertEqual(len(board["version"]), 64)
            calls = exchange([("create_task", {"board_id": board["id"], "title": "Plan"})])
            task = calls[2]["result"]["structuredContent"]
            self.assertEqual(Crapboard(directory).get_task(task["id"])["title"], "Plan")
            read = exchange([("get_task", {"task_id": task["id"]}),
                             ("get_board", {"board_id": board["id"]})])
            self.assertEqual(read[2]["result"]["structuredContent"]["version"], task["version"])
            self.assertEqual(read[3]["result"]["structuredContent"]["version"], board["version"])
            board_update = exchange([("update_board", {"board_id": board["id"],
                                                       "expected_version": board["version"],
                                                       "name": "House", "priority": 5})])[2]["result"]
            self.assertFalse(board_update["isError"])
            self.assertEqual(Crapboard(directory).get_board(board["id"])["priority"], 5)
            updated = exchange([("update_task", {"task_id": task["id"],
                                                  "expected_version": task["version"],
                                                  "priority": 5, "due_date": "2026-10-12",
                                                  "status": "Doing"})])[2]["result"]
            self.assertFalse(updated["isError"])
            self.assertEqual(updated["structuredContent"]["status"], "Doing")
            self.assertNotEqual(updated["structuredContent"]["version"], task["version"])
            errors = exchange([
                ("update_task", {"task_id": task["id"], "expected_version": task["version"],
                                 "title": "Stale"}),
                ("update_task", {"task_id": task["id"], "priority": 9}),
                ("update_task", {"task_id": task["id"], "due_date": "2026-02-30"}),
            ])
            self.assertTrue(all(errors[number]["result"]["isError"] for number in (2, 3, 4)))
            self.assertEqual(errors[2]["result"]["structuredContent"]["id"], task["id"])
            self.assertEqual(errors[2]["result"]["structuredContent"]["current_version"],
                             updated["structuredContent"]["version"])
            self.assertEqual(Crapboard(directory).get_task(task["id"])["title"], "Plan")

    def test_mutations_use_shared_dependency_and_completion_rules(self):
        with tempfile.TemporaryDirectory() as directory:
            service = Crapboard(directory)
            board = service.create_board("Home")
            parent = service.create_task(board["id"], "Project")
            child = service.create_task(board["id"], "Step", parent_id=parent["id"])
            prerequisite = service.create_task(board["id"], "Prerequisite")
            def call(name, arguments):
                return self.exchange(directory, [
                    {"id": 1, "method": "initialize", "params": {}},
                    {"id": 2, "method": "tools/call", "params": {
                        "name": name, "arguments": arguments}}])[2]["result"]
            version = service.record_version("tasks", child["id"])
            linked = call("update_task", {"task_id": child["id"], "expected_version": version,
                                          "dependencies": [prerequisite["id"]]})
            self.assertFalse(linked["isError"])
            blocked = call("update_task", {"task_id": child["id"],
                                           "expected_version": linked["structuredContent"]["version"],
                                           "status": "Doing"})
            self.assertTrue(blocked["isError"])
            self.assertIn("unfinished dependency", blocked["content"][0]["text"])
            cycle = call("update_task", {"task_id": prerequisite["id"],
                                         "expected_version": service.record_version(
                                             "tasks", prerequisite["id"]),
                                         "dependencies": [child["id"]]})
            self.assertTrue(cycle["isError"])
            self.assertIn("cycle", cycle["content"][0]["text"])
            parent_done = call("update_task", {"task_id": parent["id"],
                                               "expected_version": service.record_version(
                                                   "tasks", parent["id"]),
                                               "status": "Done"})
            self.assertTrue(parent_done["isError"])
            self.assertIn("unfinished descendants", parent_done["content"][0]["text"])

    def test_stdio_reads_share_service_records_rules_and_validation(self):
        with tempfile.TemporaryDirectory() as directory:
            service = Crapboard(directory)
            home = service.create_board("Home")
            work = service.create_board("Work")
            parent = service.create_task(home["id"], "Renovate")
            child = service.create_task(home["id"], "Paint", parent_id=parent["id"])
            prerequisite = service.create_task(work["id"], "Order paint")
            service.add_dependency(child["id"], prerequisite["id"])
            ready = service.create_task(home["id"], "Call plumber")
            archived = service.create_task(home["id"], "Old plan")
            service.archive_task(archived["id"])
            messages = [
                {"id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18",
                                                        "capabilities": {}, "clientInfo": {"name": "test",
                                                                                       "version": "1"}}},
                {"method": "notifications/initialized"},
                {"id": 2, "method": "tools/list"},
            ]
            calls = [
                ("list_boards", {}), ("get_board", {"board_id": home["id"]}),
                ("list_tasks", {"board_id": home["id"]}),
                ("get_task", {"task_id": child["id"]}),
                ("unmet_dependencies", {"task_id": child["id"]}),
                ("board_review", {"board_id": home["id"]}),
                ("what_next", {"board_id": home["id"]}),
            ]
            messages += [{"id": number, "method": "tools/call", "params": {
                "name": name, "arguments": arguments}}
                for number, (name, arguments) in enumerate(calls, 3)]
            path = Path(directory) / "tasks" / f"{ready['id']}.md"
            # A second process tests the actual MCP wire contract. Direct-edit checks follow below.
            results = self.exchange(directory, messages)
            self.assertEqual(results[1]["result"]["protocolVersion"], "2025-06-18")
            self.assertEqual(results[1]["result"]["serverInfo"]["name"], "crapboard")
            names = {tool["name"] for tool in results[2]["result"]["tools"]}
            self.assertTrue({name for name, _ in calls} <= names)
            values = {name: results[number]["result"]["structuredContent"]
                      for number, (name, _) in enumerate(calls, 3)}
            for name in ("list_boards", "list_tasks", "unmet_dependencies", "board_review",
                         "what_next"):
                values[name] = values[name]["items"]
            self.assertEqual([board["name"] for board in values["list_boards"]], ["Home", "Work"])
            self.assertEqual(values["get_board"]["name"], "Home")
            self.assertEqual([task["title"] for task in values["list_tasks"]],
                             ["Renovate", "Paint", "Call plumber"])
            self.assertEqual(values["get_task"]["title"], "Paint")
            self.assertEqual([task["title"] for task in values["unmet_dependencies"]],
                             ["Order paint"])
            self.assertEqual([item["task"]["title"] for item in values["board_review"]],
                             ["Renovate", "Paint", "Call plumber"])
            self.assertEqual([item["task"]["title"] for item in values["what_next"]],
                             ["Call plumber"])
            self.assertEqual(values["what_next"][0]["score_components"],
                             {"board_priority": 6, "task_priority": 3, "due_date": 0})

            path.write_text(path.read_text().replace('title: "Call plumber"',
                                                     'title: "Call electrician"'))
            changed = self.exchange(directory, [{"id": 1, "method": "initialize", "params": {
                "protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {
                    "name": "test", "version": "1"}}}, {"method": "notifications/initialized"},
                {"id": 2, "method": "tools/call", "params": {
                    "name": "what_next", "arguments": {"board_id": home["id"]}}}])
            self.assertEqual(changed[2]["result"]["structuredContent"]["items"][0]["task"]["title"],
                             "Call electrician")
            invalid = path.read_bytes().replace(b"priority: 3", b"priority: 9")
            path.write_bytes(invalid)
            error = self.exchange(directory, [{"id": 1, "method": "initialize", "params": {
                "protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {
                    "name": "test", "version": "1"}}}, {"method": "notifications/initialized"},
                {"id": 2, "method": "tools/call", "params": {
                    "name": "get_task", "arguments": {"task_id": ready["id"]}}},
                {"id": 3, "method": "tools/call", "params": {
                    "name": "list_tasks", "arguments": {"board_id": home["id"]}}},
                {"id": 4, "method": "tools/call", "params": {
                    "name": "list_invalid_records", "arguments": {}}}])
            self.assertEqual([task["title"] for task in
                              error[3]["result"]["structuredContent"]["items"]],
                             ["Renovate", "Paint"])
            self.assertEqual(error[4]["result"]["structuredContent"]["items"], [{
                "kind": "tasks", "id": ready["id"], "path": f"tasks/{ready['id']}.md",
                "reason": "priority must be an integer from 1 to 5"}])
            self.assertTrue(error[2]["result"]["isError"])
            self.assertIn("priority must be an integer from 1 to 5",
                          error[2]["result"]["content"][0]["text"])
            self.assertEqual(path.read_bytes(), invalid)

    def exchange(self, directory, messages):
        request = "".join(json.dumps({"jsonrpc": "2.0", **message}) + "\n"
                          for message in messages)
        process = subprocess.run([sys.executable, "-m", "crapboard.mcp", "--data-dir", directory],
                                 input=request, text=True, capture_output=True, timeout=10)
        self.assertEqual(process.returncode, 0, process.stderr)
        self.assertEqual(process.stderr, "")
        return {result["id"]: result for result in map(json.loads, process.stdout.splitlines())}
