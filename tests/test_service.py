import os
import stat
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch

from crapboard.service import ConflictError, Crapboard


class BoardAndTaskTests(unittest.TestCase):
    def test_broken_links_and_cycles_are_reported_without_rewriting_markdown(self):
        cases = (
            ("missing board", lambda text, ids: text.replace(ids["home"], "missing"),
             "board_id references a missing board", "child"),
            ("missing parent", lambda text, ids: text.replace(ids["parent"], "missing"),
             "parent_id references a missing task", "child"),
            ("cross-board parent", lambda text, ids: text.replace(ids["parent"], ids["other"]),
             "same board", "child"),
            ("parent cycle", lambda text, ids: text.replace("parent_id: null",
                                                           f'parent_id: "{ids["child"]}"'),
             "parent cycle", "parent"),
            ("missing dependency", lambda text, ids: text.replace(
                f'dependencies: ["{ids["parent"]}"]', 'dependencies: ["missing"]'),
             "dependency references a missing task", "child"),
            ("dependency cycle", lambda text, ids: text.replace("dependencies: []",
                     f'dependencies: ["{ids["child"]}"]'), "dependency cycle", "parent"),
        )
        for label, change, error, target in cases:
            with self.subTest(label=label), tempfile.TemporaryDirectory() as directory:
                service = Crapboard(directory)
                home = service.create_board("Home")
                work = service.create_board("Work")
                parent = service.create_task(home["id"], "Parent")
                child = service.create_task(home["id"], "Child", parent_id=parent["id"])
                other = service.create_task(work["id"], "Other")
                service.add_dependency(child["id"], parent["id"])
                ids = {"home": home["id"], "parent": parent["id"],
                       "child": child["id"], "other": other["id"]}
                path = Path(directory) / "tasks" / f"{ids[target]}.md"
                invalid = change(path.read_text(), ids).encode()
                path.write_bytes(invalid)
                service.rebuild_index()
                reasons = {item["id"]: item["reason"] for item in service.list_invalid_records()}
                self.assertRegex(reasons[ids[target]], error)
                with self.assertRaisesRegex(ValueError, error):
                    service.get_task(ids[target])
                self.assertEqual([board["name"] for board in service.list_boards()],
                                 ["Home", "Work"])
                self.assertEqual(service.get_task(other["id"])["title"], "Other")
                self.assertEqual(path.read_bytes(), invalid)

    def test_what_next_excludes_parent_with_unfinished_deep_descendant_after_file_edit(self):
        with tempfile.TemporaryDirectory() as directory:
            service = Crapboard(directory)
            board = service.create_board("Home")
            parent = service.create_task(board["id"], "Parent")
            child = service.create_task(board["id"], "Child", parent_id=parent["id"])
            grandchild = service.create_task(board["id"], "Grandchild", parent_id=child["id"])
            service.set_task_status(grandchild["id"], "Done")
            service.set_task_status(child["id"], "Done")
            path = Path(directory) / "tasks" / f"{grandchild['id']}.md"
            path.write_text(path.read_text().replace('status: "Done"', 'status: "To Do"'))
            suggestions = [item["task"]["id"] for item in service.what_next()]
            self.assertNotIn(parent["id"], suggestions)
            self.assertNotIn(child["id"], suggestions)
            self.assertIn(grandchild["id"], suggestions)

    def test_stale_task_update_rejects_direct_markdown_edit(self):
        with tempfile.TemporaryDirectory() as directory:
            service = Crapboard(directory)
            board = service.create_board("Home")
            task = service.create_task(board["id"], "Fix sink")
            version = service.record_version("tasks", task["id"])
            path = Path(directory) / "tasks" / f"{task['id']}.md"
            path.write_text(path.read_text().replace('title: "Fix sink"',
                                                      'title: "Repair sink"'))
            with self.assertRaises(ConflictError):
                service.update_task(task["id"], title="Call plumber",
                                    expected_version=version)
            self.assertEqual(service.get_task(task["id"])["title"], "Repair sink")

    def test_direct_markdown_edits_refresh_public_operations_and_rebuild(self):
        with tempfile.TemporaryDirectory() as directory:
            service = Crapboard(directory)
            board = service.create_board("Home")
            task = service.create_task(board["id"], "Repair sink")
            board_path = Path(directory) / "boards" / f"{board['id']}.md"
            task_path = Path(directory) / "tasks" / f"{task['id']}.md"
            board_path.write_text(board_path.read_text().replace('name: "Home"',
                                                           'name: "House"').replace(
                'priority: 3', 'priority: 5'))
            task_path.write_text(task_path.read_text().replace('title: "Repair sink"',
                                                        'title: "Fix sink"').replace(
                'status: "To Do"', 'status: "Doing"'))

            self.assertEqual(service.get_board(board["id"])["name"], "House")
            self.assertEqual(service.list_tasks(board["id"])[0]["title"], "Fix sink")
            self.assertEqual(service.get_task(task["id"])["status"], "Doing")
            self.assertEqual(service.what_next()[0]["score_components"]["board_priority"], 10)
            (Path(directory) / "index.sqlite3").unlink()
            service.rebuild_index()
            self.assertEqual(service.get_board(board["id"])["name"], "House")
            self.assertEqual(service.get_task(task["id"])["title"], "Fix sink")

    def test_invalid_direct_edit_is_preserved_and_not_served_from_stale_index(self):
        with tempfile.TemporaryDirectory() as directory:
            service = Crapboard(directory)
            board = service.create_board("Home")
            task = service.create_task(board["id"], "Repair sink")
            path = Path(directory) / "tasks" / f"{task['id']}.md"
            invalid = path.read_bytes().replace(b'priority: 3', b'priority: 9')
            path.write_bytes(invalid)
            with self.assertRaisesRegex(ValueError, "priority.*1 to 5"):
                service.get_task(task["id"])
            self.assertEqual(service.list_tasks(board["id"]), [])
            self.assertEqual(path.read_bytes(), invalid)

    def test_board_review_includes_blocked_work_and_explains_its_blockers(self):
        with tempfile.TemporaryDirectory() as directory:
            service = Crapboard(directory)
            home = service.create_board("Home")
            work = service.create_board("Work")
            parent = service.create_task(home["id"], "Renovate")
            child = service.create_task(home["id"], "Paint", parent_id=parent["id"])
            prerequisite = service.create_task(work["id"], "Order paint")
            service.add_dependency(child["id"], prerequisite["id"])
            ready = service.create_task(home["id"], "Call plumber")
            done = service.create_task(home["id"], "Paid bill")
            service.set_task_status(done["id"], "Done")
            archived = service.create_task(home["id"], "Old plan")
            service.archive_task(archived["id"])

            review = {item["task"]["title"]: item for item in service.board_review(home["id"])}
            self.assertEqual(set(review), {"Renovate", "Paint", "Call plumber"})
            self.assertEqual([item["title"] for item in review["Renovate"]["unfinished_subtasks"]],
                             ["Paint"])
            self.assertEqual([item["title"] for item in review["Paint"]["unfinished_dependencies"]],
                             ["Order paint"])
            self.assertEqual(review["Call plumber"]["unfinished_subtasks"], [])
            self.assertEqual(review["Call plumber"]["unfinished_dependencies"], [])
            self.assertEqual([item["task"]["title"] for item in service.what_next(home["id"])],
                             ["Call plumber"])
            service.archive_board(home["id"])
            self.assertEqual(service.board_review(home["id"]), [])

    def test_what_next_ranks_actionable_tasks_with_explained_scores(self):
        with tempfile.TemporaryDirectory() as directory:
            service = Crapboard(directory)
            home = service.create_board("Home")
            work = service.create_board("Work")
            service.update_board(home["id"], priority=4)
            service.update_board(work["id"], priority=2)
            today = date(2026, 10, 11)
            tasks = {}
            for title, board, priority, due in (
                ("Overdue", work, 3, "2026-10-10"),
                ("Today", home, 3, "2026-10-11"),
                ("Near", home, 3, "2026-10-14"),
                ("Undated", home, 3, None),
                ("Later", home, 3, "2026-10-15"),
            ):
                task = service.create_task(board["id"], title)
                service.update_task(task["id"], priority=priority, due_date=due)
                tasks[title] = task

            suggestions = service.what_next(today=today)
            self.assertEqual([item["task"]["title"] for item in suggestions],
                             ["Today", "Overdue", "Near", "Later", "Undated"])
            self.assertEqual([item["score"] for item in suggestions], [15, 13, 13, 11, 11])
            self.assertEqual(suggestions[0]["score_components"],
                             {"board_priority": 8, "task_priority": 3, "due_date": 4})
            self.assertEqual([item["task"]["title"] for item in
                              service.what_next(home["id"], today=today)],
                             ["Today", "Near", "Later", "Undated"])

    def test_what_next_excludes_blocked_done_nested_and_archived_work(self):
        with tempfile.TemporaryDirectory() as directory:
            service = Crapboard(directory)
            home = service.create_board("Home")
            work = service.create_board("Work")
            parent = service.create_task(home["id"], "Parent")
            child = service.create_task(home["id"], "Child", parent_id=parent["id"])
            grandchild = service.create_task(home["id"], "Grandchild", parent_id=child["id"])
            prerequisite = service.create_task(work["id"], "Prerequisite")
            blocked = service.create_task(home["id"], "Blocked")
            service.add_dependency(blocked["id"], prerequisite["id"])
            archived = service.create_task(home["id"], "Archived")
            service.archive_task(archived["id"])
            done = service.create_task(home["id"], "Done")
            service.set_task_status(done["id"], "Done")
            other = service.create_task(work["id"], "Other")
            service.archive_board(work["id"])

            self.assertEqual([item["task"]["title"] for item in service.what_next(
                today=date(2026, 10, 11))], ["Grandchild"])
            service.set_task_status(grandchild["id"], "Done")
            self.assertEqual([item["task"]["title"] for item in service.what_next(
                today=date(2026, 10, 11))], ["Child"])
            self.assertEqual(service.what_next(work["id"], today=date(2026, 10, 11)), [])

    def test_archived_board_hides_tasks_and_restores_records_after_restart(self):
        with tempfile.TemporaryDirectory() as directory:
            service = Crapboard(directory)
            board = service.create_board("Home")
            parent = service.create_task(board["id"], "Renovate")
            child = service.create_task(board["id"], "Paint", parent_id=parent["id"])
            service.update_task(child["id"], notes="Blue walls", priority=5)
            service.set_task_status(child["id"], "Doing")
            original_tasks = service.list_tasks(board["id"])

            self.assertTrue(service.archive_board(board["id"])["archived"])
            self.assertEqual(service.list_boards(), [])
            self.assertEqual(service.list_tasks(board["id"]), [])
            self.assertEqual(service.list_boards(include_archived=True)[0]["id"], board["id"])
            self.assertCountEqual(service.list_tasks(board["id"], include_archived=True),
                                  original_tasks)
            self.assertTrue((Path(directory) / "boards" / f"{board['id']}.md").exists())
            for task in original_tasks:
                self.assertTrue((Path(directory) / "tasks" / f"{task['id']}.md").exists())

            restarted = Crapboard(directory)
            self.assertEqual(restarted.list_boards(), [])
            restored = restarted.restore_board(board["id"])
            self.assertEqual(restored["id"], board["id"])
            self.assertFalse(restored["archived"])
            self.assertCountEqual(restarted.list_tasks(board["id"]), original_tasks)
            self.assertEqual([task["status"] for task in original_tasks], ["To Do", "Doing"])

    def test_archived_task_leaves_active_list_and_restores_with_record_after_restart(self):
        with tempfile.TemporaryDirectory() as directory:
            service = Crapboard(directory)
            board = service.create_board("Home")
            task = service.create_task(board["id"], "Repair sink")
            service.update_task(task["id"], notes="Call plumber", priority=5,
                                due_date="2026-10-31")
            service.set_task_status(task["id"], "Doing")
            original = service.get_task(task["id"])

            archived = service.archive_task(task["id"])
            self.assertTrue(archived["archived"])
            self.assertEqual(service.list_tasks(board["id"]), [])
            self.assertTrue((Path(directory) / "tasks" / f"{task['id']}.md").exists())
            restarted = Crapboard(directory)
            self.assertEqual(restarted.get_task(task["id"])["id"], original["id"])
            restored = restarted.restore_task(task["id"])
            self.assertEqual(restored, original)
            self.assertEqual(restarted.list_tasks(board["id"]), [original])

    def test_archived_prerequisite_keeps_dependency_link_and_completion_semantics(self):
        with tempfile.TemporaryDirectory() as directory:
            service = Crapboard(directory)
            board = service.create_board("Home")
            prerequisite = service.create_task(board["id"], "Repair sink")
            dependent = service.create_task(board["id"], "Host dinner")
            service.add_dependency(dependent["id"], prerequisite["id"])
            service.archive_task(prerequisite["id"])
            restarted = Crapboard(directory)
            self.assertEqual(restarted.get_task(dependent["id"])["dependencies"],
                             [prerequisite["id"]])
            self.assertEqual(restarted.unmet_dependencies(dependent["id"])[0]["id"],
                             prerequisite["id"])
            with self.assertRaisesRegex(ValueError, "unfinished dependency"):
                restarted.set_task_status(dependent["id"], "Doing")
            restarted.set_task_status(prerequisite["id"], "Done")
            self.assertEqual(Crapboard(directory).unmet_dependencies(dependent["id"]), [])
            self.assertEqual(Crapboard(directory).get_task(dependent["id"])["dependencies"],
                             [prerequisite["id"]])
            restored = Crapboard(directory).restore_task(prerequisite["id"])
            self.assertEqual(restored["status"], "Done")
            self.assertIn(prerequisite["id"],
                          [task["id"] for task in Crapboard(directory).list_tasks(board["id"])])

    def test_cross_board_dependencies_block_new_progress_and_show_unmet_work(self):
        with tempfile.TemporaryDirectory() as directory:
            service = Crapboard(directory)
            home = service.create_board("Home")
            work = service.create_board("Work")
            prerequisite = service.create_task(home["id"], "Repair sink")
            dependent = service.create_task(work["id"], "Host dinner")
            service.add_dependency(dependent["id"], prerequisite["id"])
            self.assertEqual(service.get_task(dependent["id"])["dependencies"],
                             [prerequisite["id"]])
            self.assertEqual(service.unmet_dependencies(dependent["id"]), [prerequisite])
            for status in ("Doing", "Done"):
                with self.assertRaisesRegex(ValueError, "unfinished dependency"):
                    service.set_task_status(dependent["id"], status)
            service.update_task(dependent["id"], notes="Prepare menu")
            self.assertEqual(Crapboard(directory).get_task(dependent["id"])["notes"],
                             "Prepare menu")
            service.set_task_status(prerequisite["id"], "Done")
            self.assertEqual(service.unmet_dependencies(dependent["id"]), [])
            service.set_task_status(dependent["id"], "Doing")
            service.set_task_status(prerequisite["id"], "To Do")
            self.assertEqual(service.get_task(dependent["id"])["status"], "Doing")
            self.assertEqual(service.unmet_dependencies(dependent["id"]),
                             [service.get_task(prerequisite["id"])])
            with self.assertRaisesRegex(ValueError, "unfinished dependency"):
                service.set_task_status(dependent["id"], "Done")
            self.assertEqual(service.get_task(dependent["id"])["status"], "Doing")

    def test_dependency_cycles_are_rejected_without_changing_records(self):
        with tempfile.TemporaryDirectory() as directory:
            service = Crapboard(directory)
            board = service.create_board("Home")
            first = service.create_task(board["id"], "First")
            second = service.create_task(board["id"], "Second")
            third = service.create_task(board["id"], "Third")
            service.add_dependency(first["id"], second["id"])
            service.add_dependency(second["id"], third["id"])
            for task_id, dependency_id in ((third["id"], first["id"]),
                                           (second["id"], first["id"]),
                                           (first["id"], first["id"])):
                with self.assertRaisesRegex(ValueError, "cycle"):
                    service.add_dependency(task_id, dependency_id)
            restarted = Crapboard(directory)
            self.assertEqual(restarted.get_task(third["id"])["dependencies"], [])
            self.assertEqual(restarted.get_task(first["id"])["dependencies"], [second["id"]])
            service.remove_dependency(first["id"], second["id"])
            self.assertEqual(Crapboard(directory).get_task(first["id"])["dependencies"], [])

    def test_moving_nested_task_tree_preserves_ids_and_parents_after_restart(self):
        with tempfile.TemporaryDirectory() as directory:
            service = Crapboard(directory)
            home = service.create_board("Home")
            work = service.create_board("Work")
            ancestor = service.create_task(home["id"], "House")
            root = service.create_task(home["id"], "Renovate", parent_id=ancestor["id"])
            child = service.create_task(home["id"], "Paint", parent_id=root["id"])
            grandchild = service.create_task(home["id"], "Prime", parent_id=child["id"])
            other = service.create_task(home["id"], "Garden")

            service.move_task_tree(root["id"], work["id"])

            restarted = Crapboard(directory)
            moved = {task["id"]: task for task in restarted.list_tasks(work["id"])}
            self.assertEqual(set(moved), {root["id"], child["id"], grandchild["id"]})
            self.assertIsNone(moved[root["id"]]["parent_id"])
            self.assertEqual(moved[child["id"]]["parent_id"], root["id"])
            self.assertEqual(moved[grandchild["id"]]["parent_id"], child["id"])
            self.assertEqual({task["id"] for task in restarted.list_tasks(home["id"])},
                             {ancestor["id"], other["id"]})

    def test_invalid_tree_move_keeps_original_tree(self):
        with tempfile.TemporaryDirectory() as directory:
            service = Crapboard(directory)
            home = service.create_board("Home")
            parent = service.create_task(home["id"], "Renovate")
            child = service.create_task(home["id"], "Paint", parent_id=parent["id"])
            with self.assertRaises(KeyError):
                service.move_task_tree(parent["id"], "missing")
            restarted = Crapboard(directory)
            self.assertEqual(restarted.get_task(parent["id"]), parent)
            self.assertEqual(restarted.get_task(child["id"]), child)

    def test_failed_tree_move_restores_all_records(self):
        with tempfile.TemporaryDirectory() as directory:
            service = Crapboard(directory)
            home = service.create_board("Home")
            work = service.create_board("Work")
            parent = service.create_task(home["id"], "Renovate")
            child = service.create_task(home["id"], "Paint", parent_id=parent["id"])
            original_replace = Path.replace
            replacements = 0

            def fail_second_replace(path, destination):
                nonlocal replacements
                replacements += 1
                if replacements == 2:
                    raise OSError("disk write failed")
                return original_replace(path, destination)

            with patch.object(Path, "replace", fail_second_replace):
                with self.assertRaisesRegex(OSError, "disk write failed"):
                    service.move_task_tree(parent["id"], work["id"])

            restarted = Crapboard(directory)
            self.assertEqual(restarted.get_task(parent["id"]), parent)
            self.assertEqual(restarted.get_task(child["id"]), child)
            self.assertEqual({task["id"] for task in restarted.list_tasks(home["id"])},
                             {parent["id"], child["id"]})
            self.assertEqual(restarted.list_tasks(work["id"]), [])

    def test_nested_tasks_keep_details_and_completion_rules(self):
        with tempfile.TemporaryDirectory() as directory:
            service = Crapboard(directory)
            board = service.create_board("Home")
            parent = service.create_task(board["id"], "Renovate")
            child = service.create_task(board["id"], "Paint", parent_id=parent["id"])
            grandchild = service.create_task(board["id"], "Prime", parent_id=child["id"])
            service.update_task(grandchild["id"], notes="Two coats", priority=5,
                                due_date="2026-10-31")
            self.assertEqual(service.get_task(grandchild["id"])["parent_id"], child["id"])
            self.assertEqual(Crapboard(directory).get_task(grandchild["id"])["notes"], "Two coats")
            self.assertEqual(service.get_task(grandchild["id"])["priority"], 5)
            self.assertEqual(service.get_task(grandchild["id"])["due_date"], "2026-10-31")
            with self.assertRaisesRegex(ValueError, "unfinished"):
                service.set_task_status(parent["id"], "Done")
            with self.assertRaisesRegex(ValueError, "unfinished"):
                service.set_task_status(child["id"], "Done")
            service.set_task_status(grandchild["id"], "Done")
            service.set_task_status(child["id"], "Done")
            service.set_task_status(parent["id"], "Done")
            service.set_task_status(grandchild["id"], "Doing")
            self.assertEqual(service.get_task(child["id"])["status"], "To Do")
            self.assertEqual(service.get_task(parent["id"])["status"], "To Do")

    def test_subtasks_reject_cross_board_parents_and_cycles(self):
        with tempfile.TemporaryDirectory() as directory:
            service = Crapboard(directory)
            home = service.create_board("Home")
            work = service.create_board("Work")
            parent = service.create_task(home["id"], "Renovate")
            child = service.create_task(home["id"], "Paint", parent_id=parent["id"])
            with self.assertRaisesRegex(ValueError, "same board"):
                service.create_task(work["id"], "Wrong", parent_id=parent["id"])
            with self.assertRaisesRegex(ValueError, "cycle"):
                service.update_task(parent["id"], parent_id=child["id"])
            with self.assertRaisesRegex(ValueError, "cycle"):
                service.update_task(child["id"], parent_id=child["id"])
            self.assertIsNone(service.get_task(parent["id"])["parent_id"])

    def test_creating_unfinished_subtask_reopens_done_parent(self):
        with tempfile.TemporaryDirectory() as directory:
            service = Crapboard(directory)
            board = service.create_board("Home")
            parent = service.create_task(board["id"], "Renovate")
            service.set_task_status(parent["id"], "Done")
            child = service.create_task(board["id"], "Paint", parent_id=parent["id"])
            self.assertEqual(child["status"], "To Do")
            self.assertEqual(Crapboard(directory).get_task(parent["id"])["status"], "To Do")

    def test_task_status_persists_and_invalid_status_preserves_record(self):
        with tempfile.TemporaryDirectory() as directory:
            service = Crapboard(directory)
            board = service.create_board("Home")
            task = service.create_task(board["id"], "Fix sink")
            self.assertEqual(task["status"], "To Do")

            for status in ("Doing", "Done", "To Do"):
                changed = service.set_task_status(task["id"], status)
                self.assertEqual(changed["status"], status)
                self.assertEqual(Crapboard(directory).get_task(task["id"])["status"], status)

            saved = service.get_task(task["id"])
            for status in ("Blocked", "todo", "", None):
                with self.subTest(status=status):
                    with self.assertRaisesRegex(ValueError, "status"):
                        service.set_task_status(task["id"], status)
                    self.assertEqual(Crapboard(directory).get_task(task["id"]), saved)

    def test_task_details_persist_after_restart_and_due_date_can_be_cleared(self):
        with tempfile.TemporaryDirectory() as directory:
            service = Crapboard(directory)
            board = service.create_board("Home")
            task = service.create_task(board["id"], "Fix sink")
            edited = service.update_task(
                task["id"], title="Repair sink", notes="Call plumber\n**Urgent**",
                priority=5, due_date="2026-10-31",
            )
            self.assertEqual(edited["title"], "Repair sink")
            self.assertEqual(edited["notes"], "Call plumber\n**Urgent**")
            self.assertEqual(edited["priority"], 5)
            self.assertEqual(edited["due_date"], "2026-10-31")
            restarted = Crapboard(directory)
            self.assertEqual(restarted.get_task(task["id"]), edited)
            service.update_task(task["id"], due_date=None)
            cleared = Crapboard(directory).get_task(task["id"])
            self.assertIsNone(cleared["due_date"])
            self.assertEqual(cleared["notes"], "Call plumber\n**Urgent**")
            self.assertEqual(cleared["priority"], 5)

    def test_invalid_task_details_leave_saved_task_unchanged(self):
        with tempfile.TemporaryDirectory() as directory:
            service = Crapboard(directory)
            board = service.create_board("Home")
            task = service.create_task(board["id"], "Fix sink")
            invalid = [
                {"priority": 0}, {"priority": 6}, {"priority": "3"},
                {"priority": True}, {"due_date": "2026-02-30"},
                {"due_date": "31/10/2026"}, {"due_date": "20261031"},
            ]
            for fields in invalid:
                with self.subTest(fields=fields):
                    with self.assertRaises(ValueError):
                        service.update_task(task["id"], title="Changed", **fields)
                    self.assertEqual(Crapboard(directory).get_task(task["id"]), task)

    def test_renaming_and_prioritizing_board_preserves_task_association_after_restart(self):
        with tempfile.TemporaryDirectory() as directory:
            service = Crapboard(directory)
            board = service.create_board("Home")
            task = service.create_task(board["id"], "Fix sink")

            updated = service.update_board(board["id"], name="House", priority=5)

            self.assertEqual(updated["id"], board["id"])
            self.assertEqual(updated["name"], "House")
            self.assertEqual(updated["priority"], 5)
            restarted = Crapboard(directory)
            self.assertEqual(restarted.get_board(board["id"])["name"], "House")
            self.assertEqual(restarted.get_board(board["id"])["priority"], 5)
            self.assertEqual(restarted.list_tasks(board["id"])[0]["id"], task["id"])

    def test_invalid_priority_rejects_entire_board_edit(self):
        with tempfile.TemporaryDirectory() as directory:
            service = Crapboard(directory)
            board = service.create_board("Home")
            for priority in (0, 6, "3", 2.5, True):
                with self.subTest(priority=priority):
                    with self.assertRaisesRegex(ValueError, "priority.*1 to 5"):
                        service.update_board(board["id"], name="Changed", priority=priority)
                    self.assertEqual(service.get_board(board["id"])["name"], "Home")
                    self.assertEqual(service.get_board(board["id"])["priority"], 3)

    def test_board_accepts_every_priority_from_one_to_five(self):
        with tempfile.TemporaryDirectory() as directory:
            service = Crapboard(directory)
            board = service.create_board("Home")
            for priority in range(1, 6):
                with self.subTest(priority=priority):
                    service.update_board(board["id"], priority=priority)
                    self.assertEqual(service.get_board(board["id"])["priority"], priority)

    def test_board_and_task_survive_restart_and_index_rebuild(self):
        with tempfile.TemporaryDirectory() as directory:
            data = Path(directory)
            service = Crapboard(data)
            board = service.create_board("Home")
            task = service.create_task(board["id"], "Fix sink")

            self.assertEqual(service.get_board(board["id"])["name"], "Home")
            self.assertEqual(service.list_tasks(board["id"])[0]["title"], "Fix sink")
            self.assertNotEqual(board["id"], task["id"])
            self.assertEqual(task["board_id"], board["id"])

            (data / "index.sqlite3").unlink()
            restarted = Crapboard(data)
            self.assertEqual(restarted.list_boards()[0]["id"], board["id"])
            self.assertEqual(restarted.get_task(task["id"])["title"], "Fix sink")
            self.assertTrue((data / "boards" / f"{board['id']}.md").exists())
            self.assertTrue((data / "tasks" / f"{task['id']}.md").exists())

    def test_task_requires_an_existing_board(self):
        with tempfile.TemporaryDirectory() as directory:
            service = Crapboard(Path(directory))
            with self.assertRaises(KeyError):
                service.create_task("missing", "Fix sink")


class InvalidRecordTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.data = Path(directory.name)
        self.service = Crapboard(self.data)
        self.home = self.service.create_board("Home")

    def path(self, task):
        return self.data / "tasks" / f"{task['id']}.md"

    def corrupt(self, task):
        """Break a field while leaving the record's links readable."""
        path = self.path(task)
        path.write_text(path.read_text().replace("priority: 3", "priority: 9"))

    def reasons(self, service=None):
        return {item["path"]: item["reason"]
                for item in (service or self.service).list_invalid_records()}

    def test_unreadable_files_do_not_affect_other_records_or_startup(self):
        good = self.service.create_task(self.home["id"], "Good")
        template = self.path(good).read_text()
        contents = {
            "empty": b"",
            "truncated": b'---\nid: "truncated"\n',
            "encoding": b"---\n\xff\n---\n",
            "json": b"---\nid: nope\n---\n",
            "nested": b"---\nid: " + b"[" * 100_000 + b"\n---\n",
            "list-parent": template.replace(good["id"], "list-parent").replace(
                "parent_id: null", 'parent_id: ["x"]').encode(),
            "renamed": template.encode(),
            "no-parent": template.replace(good["id"], "no-parent").replace(
                "parent_id: null\n", "").encode(),
            "no-due-date": template.replace(good["id"], "no-due-date").replace(
                "due_date: null\n", "").encode(),
        }
        for name, content in contents.items():
            (self.data / "tasks" / f"{name}.md").write_bytes(content)
        (self.data / "tasks" / "folder.md").mkdir()
        (self.data / "boards" / "broken.md").write_bytes(b"")

        for service in (self.service, Crapboard(self.data)):
            self.assertEqual([task["title"] for task in service.list_tasks(self.home["id"])],
                             ["Good"])
            self.assertEqual([item["task"]["title"] for item in service.what_next()], ["Good"])
            reasons = self.reasons(service)
            self.assertEqual(set(reasons), {f"tasks/{name}.md" for name in contents}
                             | {"tasks/folder.md", "boards/broken.md"})
            self.assertTrue(all(reasons.values()))

        self.service.update_task(good["id"], title="Better", status="Done")
        self.service.create_task(self.home["id"], "Another")
        for name, content in contents.items():
            self.assertEqual((self.data / "tasks" / f"{name}.md").read_bytes(), content)

    def test_records_linked_to_an_invalid_record_are_skipped_until_it_is_repaired(self):
        prerequisite = self.service.create_task(self.home["id"], "Prerequisite")
        dependent = self.service.create_task(self.home["id"], "Dependent")
        self.service.add_dependency(dependent["id"], prerequisite["id"])
        child = self.service.create_task(self.home["id"], "Child", parent_id=dependent["id"])
        self.service.create_task(self.home["id"], "Unrelated")
        original = self.path(prerequisite).read_bytes()
        self.corrupt(prerequisite)

        self.assertEqual([task["title"] for task in self.service.list_tasks(self.home["id"])],
                         ["Unrelated"])
        reasons = {item["id"]: item["reason"] for item in self.service.list_invalid_records()}
        self.assertEqual(set(reasons), {prerequisite["id"], dependent["id"], child["id"]})
        self.assertIn("priority", reasons[prerequisite["id"]])
        self.assertIn(f"invalid task {prerequisite['id']}", reasons[dependent["id"]])
        self.assertIn(f"invalid task {dependent['id']}", reasons[child["id"]])

        self.path(prerequisite).write_bytes(original)
        self.assertEqual(self.service.list_invalid_records(), [])
        self.assertEqual(len(self.service.list_tasks(self.home["id"])), 4)

    def test_tasks_on_an_invalid_board_are_skipped_with_other_boards_intact(self):
        task = self.service.create_task(self.home["id"], "Stranded")
        work = self.service.create_board("Work")
        (self.data / "boards" / f"{self.home['id']}.md").write_text("broken")
        self.assertEqual([board["id"] for board in self.service.list_boards()], [work["id"]])
        self.assertIn(f"invalid board {self.home['id']}", self.reasons()[f"tasks/{task['id']}.md"])
        with self.assertRaisesRegex(ValueError, "Invalid Markdown record"):
            self.service.create_task(self.home["id"], "New")
        self.service.create_task(work["id"], "New")

    def test_writes_refuse_to_touch_or_link_to_an_invalid_record(self):
        broken = self.service.create_task(self.home["id"], "Broken")
        good = self.service.create_task(self.home["id"], "Good")
        work = self.service.create_board("Work")
        self.corrupt(broken)
        before = {path: path.read_bytes() for path in (self.data / "tasks").glob("*.md")}
        writes = {
            "update": lambda: self.service.update_task(broken["id"], title="Changed"),
            "status": lambda: self.service.set_task_status(broken["id"], "Done"),
            "archive": lambda: self.service.archive_task(broken["id"]),
            "move": lambda: self.service.move_task_tree(broken["id"], work["id"]),
            "subtask": lambda: self.service.create_task(self.home["id"], "Sub",
                                                        parent_id=broken["id"]),
            "dependency": lambda: self.service.add_dependency(good["id"], broken["id"]),
            "dependencies": lambda: self.service.update_task(good["id"],
                                                             dependencies=[broken["id"]]),
            "parent": lambda: self.service.update_task(good["id"], parent_id=broken["id"]),
            "preview": lambda: self.service.preview_changes(
                [{"action": "archive_task", "task_id": broken["id"]}]),
        }
        for label, write in writes.items():
            with self.subTest(write=label):
                with self.assertRaisesRegex(ValueError, f"tasks/{broken['id']}.md: priority"):
                    write()
                self.assertEqual({path: path.read_bytes()
                                  for path in (self.data / "tasks").glob("*.md")}, before)

    def test_parent_cannot_be_finished_or_moved_past_an_invalid_subtask(self):
        parent = self.service.create_task(self.home["id"], "Parent")
        middle = self.service.create_task(self.home["id"], "Middle", parent_id=parent["id"])
        child = self.service.create_task(self.home["id"], "Child", parent_id=middle["id"])
        work = self.service.create_board("Work")
        self.service.set_task_status(child["id"], "Done")
        self.service.set_task_status(middle["id"], "Done")
        self.corrupt(child)
        for write in (lambda: self.service.set_task_status(parent["id"], "Done"),
                      lambda: self.service.update_task(parent["id"], status="Done"),
                      lambda: self.service.move_task_tree(parent["id"], work["id"])):
            with self.assertRaisesRegex(ValueError, f"invalid subtask.*{child['id']}"):
                write()
        self.assertEqual(self.service.get_task(parent["id"]), parent)
        self.service.update_task(parent["id"], title="Still editable")

    def test_bulk_changes_work_alongside_an_invalid_record(self):
        broken = self.service.create_task(self.home["id"], "Broken")
        good = self.service.create_task(self.home["id"], "Good")
        self.corrupt(broken)
        invalid = self.path(broken).read_bytes()
        (self.data / "tasks" / "folder.md").mkdir()
        proposal = self.service.preview_changes(
            [{"action": "archive_board", "board_id": self.home["id"]}])
        self.assertEqual([effect["id"] for effect in proposal["effects"]], [good["id"]])
        self.service.commit_preview(proposal["preview_id"], confirm=True)
        self.assertTrue(self.service.get_board(self.home["id"])["archived"])
        self.assertEqual(self.path(broken).read_bytes(), invalid)


class DurableWriteTests(unittest.TestCase):
    def test_record_writes_sync_the_file_before_rename_and_the_directory_after(self):
        with tempfile.TemporaryDirectory() as directory:
            service = Crapboard(directory)
            home = service.create_board("Home")
            work = service.create_board("Work")
            task = service.create_task(home["id"], "Task")
            path = Path(directory) / "tasks" / f"{task['id']}.md"
            proposal = service.preview_changes(
                [{"action": "archive_task", "task_id": task["id"]}])
            writes = {
                "commit": lambda: service.commit_preview(proposal["preview_id"], confirm=True),
                "update": lambda: service.update_task(task["id"], title="Changed"),
                "move": lambda: service.move_task_tree(task["id"], work["id"]),
            }
            original_fsync, original_replace = os.fsync, Path.replace
            for label, write in writes.items():
                events = []

                def fsync(descriptor):
                    mode = os.fstat(descriptor).st_mode
                    events.append("sync directory" if stat.S_ISDIR(mode) else "sync file")
                    original_fsync(descriptor)

                def replace(source, target):
                    if Path(target) == path:
                        events.append("rename")
                    return original_replace(source, target)

                with self.subTest(write=label), patch("os.fsync", fsync), \
                        patch.object(Path, "replace", replace):
                    write()
                    self.assertEqual(events, ["sync file", "rename", "sync directory"])


if __name__ == "__main__":
    unittest.main()
