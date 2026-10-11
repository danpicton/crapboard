import tempfile
import unittest
from pathlib import Path

from taskboards.service import TaskBoards


class BoardAndTaskTests(unittest.TestCase):
    def test_board_and_task_survive_restart_and_index_rebuild(self):
        with tempfile.TemporaryDirectory() as directory:
            data = Path(directory)
            service = TaskBoards(data)
            board = service.create_board("Home")
            task = service.create_task(board["id"], "Fix sink")

            self.assertEqual(service.get_board(board["id"])["name"], "Home")
            self.assertEqual(service.list_tasks(board["id"])[0]["title"], "Fix sink")
            self.assertNotEqual(board["id"], task["id"])
            self.assertEqual(task["board_id"], board["id"])

            (data / "index.sqlite3").unlink()
            restarted = TaskBoards(data)
            self.assertEqual(restarted.list_boards()[0]["id"], board["id"])
            self.assertEqual(restarted.get_task(task["id"])["title"], "Fix sink")
            self.assertTrue((data / "boards" / f"{board['id']}.md").exists())
            self.assertTrue((data / "tasks" / f"{task['id']}.md").exists())

    def test_task_requires_an_existing_board(self):
        with tempfile.TemporaryDirectory() as directory:
            service = TaskBoards(Path(directory))
            with self.assertRaises(KeyError):
                service.create_task("missing", "Fix sink")


if __name__ == "__main__":
    unittest.main()
