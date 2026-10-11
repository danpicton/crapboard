import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from taskboards.service import TaskBoards


class MCPReadContractTests(unittest.TestCase):
    def test_stdio_reads_share_service_records_rules_and_validation(self):
        with tempfile.TemporaryDirectory() as directory:
            service = TaskBoards(directory)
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
                    "name": "what_next", "arguments": {"board_id": home["id"]}}}])
            self.assertTrue(error[2]["result"]["isError"])
            self.assertIn("priority must be an integer from 1 to 5",
                          error[2]["result"]["content"][0]["text"])
            self.assertEqual(path.read_bytes(), invalid)

    def exchange(self, directory, messages):
        request = "".join(json.dumps({"jsonrpc": "2.0", **message}) + "\n"
                          for message in messages)
        process = subprocess.run([sys.executable, "-m", "taskboards.mcp", "--data-dir", directory],
                                 input=request, text=True, capture_output=True, timeout=10)
        self.assertEqual(process.returncode, 0, process.stderr)
        self.assertEqual(process.stderr, "")
        return {result["id"]: result for result in map(json.loads, process.stdout.splitlines())}
