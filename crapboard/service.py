"""Public board and task operations backed by Markdown records."""

import json
import hashlib
import base64
import os
import sqlite3
import threading
import tempfile
import uuid
from contextlib import closing
from functools import wraps
from datetime import date
from pathlib import Path


_UNSET = object()


class ConflictError(ValueError):
    """The Markdown record changed since an editor read it."""


def _reachable(start_id, target_id, links):
    pending = [start_id]
    seen = set()
    while pending:
        current_id = pending.pop()
        if current_id == target_id:
            return True
        if current_id not in seen:
            seen.add(current_id)
            pending.extend(links(current_id))
    return False


def _descendant_ids(task_id, tasks):
    children = {}
    for task in tasks:
        children.setdefault(task["parent_id"], []).append(task["id"])
    pending = list(children.get(task_id, []))
    descendants = set()
    while pending:
        child_id = pending.pop()
        if child_id not in descendants:
            descendants.add(child_id)
            pending.extend(children.get(child_id, []))
    return descendants


def _in_cycle(task_id, tasks, links):
    return any(_reachable(linked_id, task_id,
                          lambda current: links(tasks[current]) if current in tasks else [])
               for linked_id in links(tasks[task_id]))


def _link_problem(task, boards, tasks, invalid):
    """Explain why a task's links cannot be followed, or return None when they can."""
    def unusable(field, kind, record_id):
        noun = kind.removesuffix("s")
        if (kind, record_id) in invalid:
            return f"{field} references invalid {noun} {record_id}"
        return f"{field} references a missing {noun}"

    if task["board_id"] not in boards:
        return unusable("board_id", "boards", task["board_id"])
    parent_id = task["parent_id"]
    if parent_id is not None:
        if parent_id not in tasks:
            return unusable("parent_id", "tasks", parent_id)
        if tasks[parent_id]["board_id"] != task["board_id"]:
            return "a subtask parent must be on the same board"
    if len(task["dependencies"]) != len(set(task["dependencies"])):
        return "duplicate dependency"
    for dependency_id in task["dependencies"]:
        if dependency_id not in tasks:
            return unusable("dependency", "tasks", dependency_id)
    return None


def _set_aside_broken_links(boards, tasks, invalid):
    """Move tasks with unusable links, and tasks relying on them, from tasks to invalid."""
    def set_aside(problems):
        for task_id, reason in problems.items():
            invalid["tasks", task_id] = {"reason": reason,
                                         "parent_id": tasks.pop(task_id)["parent_id"]}

    cycles = {}
    for task_id in tasks:
        if _in_cycle(task_id, tasks, lambda task: [task["parent_id"]] if task["parent_id"] else []):
            cycles[task_id] = "task parent cycle is not allowed"
        elif _in_cycle(task_id, tasks, lambda task: task["dependencies"]):
            cycles[task_id] = "dependency cycle is not allowed"
    set_aside(cycles)
    # Each pass can strand further tasks, so repeat until every remaining link is usable.
    while problems := {task_id: problem for task_id, task in tasks.items()
                       if (problem := _link_problem(task, boards, tasks, invalid))}:
        set_aside(problems)


# Keep score policy separate from stored priorities so ranking can be tuned later.
RANKING_WEIGHTS = {"board_priority": 2, "overdue": 6, "today": 4, "near_due": 2}


def _record_text(record):
    metadata = {key: value for key, value in record.items() if key != "notes"}
    lines = ["---"]
    lines.extend(f"{key}: {json.dumps(value)}" for key, value in metadata.items())
    lines.extend(["---", record.get("notes", "")])
    return "\n".join(lines).rstrip() + "\n"


def _write_synced(path, content):
    """Write bytes that will survive a power cut once this returns."""
    with path.open("wb") as file:
        file.write(content)
        file.flush()
        os.fsync(file.fileno())


def _sync_directory(path):
    """Make completed renames in a directory durable."""
    if os.name == "nt":  # Windows cannot open a directory to sync it.
        return
    descriptor = os.open(path, os.O_RDONLY)
    try:
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


def _read_record(path):
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except UnicodeError as error:
        raise ValueError("invalid UTF-8") from error
    if not lines or lines[0] != "---":
        raise ValueError("the file must start with a --- metadata block")
    try:
        end = lines.index("---", 1)
        pairs = [line.split(": ", 1) for line in lines[1:end]]
        if any(len(pair) != 2 for pair in pairs) or len({pair[0] for pair in pairs}) != len(pairs):
            raise ValueError("Invalid metadata")
        metadata = dict(pairs)
        record = {key: json.loads(value) for key, value in metadata.items()}
    except (ValueError, RecursionError) as error:
        raise ValueError("metadata must be unique 'key: JSON value' lines ending with ---") from error
    record["notes"] = "\n".join(lines[end + 1 :]).strip("\n")
    return record


def _validate_record(kind, path, record):
    def invalid(reason):
        raise ValueError(reason)

    if not isinstance(record.get("id"), str) or record["id"] != path.stem:
        invalid("id must match filename")
    if not isinstance(record.get("notes"), str):
        invalid("notes must be Markdown text")
    if type(record.get("priority")) is not int or not 1 <= record["priority"] <= 5:
        invalid("priority must be an integer from 1 to 5")
    if type(record.get("archived")) is not bool:
        invalid("archived must be true or false")
    if kind == "boards":
        if not isinstance(record.get("name"), str) or not record["name"].strip():
            invalid("name is required")
        return
    if not isinstance(record.get("board_id"), str) or not record["board_id"]:
        invalid("board_id is required")
    if not isinstance(record.get("title"), str) or not record["title"].strip():
        invalid("title is required")
    if record.get("status") not in ("To Do", "Doing", "Done"):
        invalid("status must be To Do, Doing, or Done")
    for key in ("parent_id", "due_date"):
        if key not in record:
            invalid(f"{key} is required; use null when there is none")
    if record["parent_id"] is not None and not isinstance(record["parent_id"], str):
        invalid("parent_id must be a task ID or null")
    dependencies = record.get("dependencies")
    if not isinstance(dependencies, list) or any(not isinstance(item, str)
                                                for item in dependencies):
        invalid("dependencies must be a list of task IDs")
    due_date = record.get("due_date")
    if due_date is not None:
        if not isinstance(due_date, str):
            invalid("due_date must be YYYY-MM-DD or null")
        try:
            if date.fromisoformat(due_date).isoformat() != due_date:
                invalid("due_date must be YYYY-MM-DD")
        except ValueError as error:
            invalid(f"due_date must be a valid YYYY-MM-DD date ({error})")


class Crapboard:
    """Shared board and task service; callers use stable IDs."""

    def __init__(self, data_dir):
        self.data_dir = Path(data_dir).expanduser().resolve()
        (self.data_dir / "boards").mkdir(parents=True, exist_ok=True)
        (self.data_dir / "tasks").mkdir(parents=True, exist_ok=True)
        self._thread_lock = threading.RLock()
        self._lock_depth = 0
        self._lock_path = self.data_dir / ".service-lock.sqlite3"
        self.index_path = self.data_dir / "index.sqlite3"
        self.rebuild_index()

    def rebuild_index(self):
        """Index every usable record, setting invalid ones aside without changing them."""
        # Taken first so an edit made while reading is noticed by the next refresh.
        signature = self._record_signature()
        boards, tasks, orders, invalid = {}, {}, {}, {}
        previous_order = {}
        if self.index_path.exists():
            try:
                with closing(sqlite3.connect(self.index_path)) as database:
                    previous_order = {row[0]: position for position, row in enumerate(
                        database.execute("SELECT id FROM records ORDER BY rowid"))}
            except sqlite3.DatabaseError:
                previous_order = {}
        for kind in ("boards", "tasks"):
            for path in sorted((self.data_dir / kind).glob("*.md")):
                record = {}
                try:
                    record = _read_record(path)
                    _validate_record(kind, path, record)
                    if record["id"] in orders:
                        raise ValueError("duplicate record ID")
                    orders[record["id"]] = previous_order.get(
                        record["id"], len(previous_order) + path.stat().st_mtime_ns)
                except (OSError, ValueError) as error:
                    reason = (f"the file cannot be read ({error.strerror})"
                              if isinstance(error, OSError) else str(error))
                    invalid[kind, path.stem] = {"reason": reason,
                                                "parent_id": record.get("parent_id")}
                    continue
                (boards if kind == "boards" else tasks)[record["id"]] = record
        _set_aside_broken_links(boards, tasks, invalid)
        records = [(orders[record["id"]], record["id"], kind, record.get("board_id"),
                    json.dumps(record))
                   for kind, group in (("boards", boards), ("tasks", tasks))
                   for record in group.values()]
        records.sort(key=lambda row: row[0])
        temporary = self.index_path.with_name(f"index.{uuid.uuid4().hex}.tmp")
        try:
            with closing(sqlite3.connect(temporary)) as database, database:
                database.execute(
                    "CREATE TABLE records (id TEXT PRIMARY KEY, kind TEXT NOT NULL, "
                    "board_id TEXT, payload TEXT NOT NULL)"
                )
                database.executemany("INSERT INTO records VALUES (?, ?, ?, ?)",
                                     (row[1:] for row in records))
            temporary.replace(self.index_path)
        finally:
            temporary.unlink(missing_ok=True)
        self._invalid = invalid
        self._index_signature = signature

    def _record_signature(self):
        signature = []
        for kind in ("boards", "tasks"):
            for path in sorted((self.data_dir / kind).glob("*.md")):
                try:
                    digest = hashlib.sha256(path.read_bytes()).digest()
                except OSError:
                    digest = None
                signature.append((kind, path.name, digest))
        return tuple(signature)

    def _refresh_index(self):
        if not self.index_path.exists() or self._record_signature() != self._index_signature:
            self.rebuild_index()

    def _save(self, kind, record):
        path = self.data_dir / kind / f"{record['id']}.md"
        temporary = path.with_suffix(".tmp")
        try:
            _write_synced(temporary, _record_text(record).encode("utf-8"))
            temporary.replace(path)
        finally:
            temporary.unlink(missing_ok=True)
        _sync_directory(path.parent)
        with closing(sqlite3.connect(self.index_path)) as database, database:
            database.execute(
                "INSERT OR REPLACE INTO records VALUES (?, ?, ?, ?)",
                (record["id"], kind, record.get("board_id"), json.dumps(record)),
            )
        return record

    def list_invalid_records(self):
        """List records left out of every other result, with the reason to repair each one."""
        self._refresh_index()
        return [{"kind": kind, "id": record_id, "path": f"{kind}/{record_id}.md",
                 "reason": problem["reason"]}
                for (kind, record_id), problem in sorted(self._invalid.items())]

    def _reject_invalid_subtasks(self, task_ids):
        """Stop a change to a whole task tree when part of that tree is set aside."""
        for (kind, record_id), problem in self._invalid.items():
            parent_id = problem["parent_id"]
            if kind == "tasks" and isinstance(parent_id, str) and parent_id in task_ids:
                raise ValueError(f"Repair the invalid subtask first: tasks/{record_id}.md: "
                                 f"{problem['reason']}")

    def record_version(self, kind, record_id):
        """Return a token for the exact Markdown bytes currently on disk."""
        if kind not in ("boards", "tasks"):
            raise ValueError("Unknown record kind")
        self._get(kind, record_id)
        path = self.data_dir / kind / f"{record_id}.md"
        return hashlib.sha256(path.read_bytes()).hexdigest()

    def _check_version(self, kind, record_id, expected_version):
        if expected_version is not None and self.record_version(kind, record_id) != expected_version:
            raise ConflictError("This record changed since the editor opened it")

    def _get(self, kind, record_id):
        self._refresh_index()
        with closing(sqlite3.connect(self.index_path)) as database, database:
            row = database.execute(
                "SELECT payload FROM records WHERE id = ? AND kind = ?", (record_id, kind)
            ).fetchone()
        if row is None:
            if problem := self._invalid.get((kind, record_id)):
                raise ValueError(f"Invalid Markdown record: {kind}/{record_id}.md: "
                                 f"{problem['reason']}")
            raise KeyError(record_id)
        return json.loads(row[0])

    def _list(self, kind, board_id=None):
        self._refresh_index()
        query = "SELECT payload FROM records WHERE kind = ?"
        arguments = [kind]
        if board_id is not None:
            query += " AND board_id = ?"
            arguments.append(board_id)
        query += " ORDER BY rowid"
        with closing(sqlite3.connect(self.index_path)) as database, database:
            return [json.loads(row[0]) for row in database.execute(query, arguments)]

    def create_board(self, name):
        name = name.strip()
        if not name:
            raise ValueError("Board name is required")
        return self._save(
            "boards", {"id": uuid.uuid4().hex, "name": name, "priority": 3,
                       "archived": False, "notes": ""}
        )

    def get_board(self, board_id):
        return self._get("boards", board_id)

    def update_board(self, board_id, *, name=None, priority=None, expected_version=None):
        board = self.get_board(board_id)
        self._check_version("boards", board_id, expected_version)
        if name is not None:
            if not isinstance(name, str) or not name.strip():
                raise ValueError("Board name is required")
            board["name"] = name.strip()
        if priority is not None:
            if type(priority) is not int or not 1 <= priority <= 5:
                raise ValueError("Board priority must be an integer from 1 to 5")
            board["priority"] = priority
        return self._save("boards", board)

    def list_boards(self, *, include_archived=False):
        boards = self._list("boards")
        return boards if include_archived else [board for board in boards
                                                if not board.get("archived", False)]

    def archive_board(self, board_id, *, expected_version=None):
        board = self.get_board(board_id)
        self._check_version("boards", board_id, expected_version)
        if not board.get("archived", False):
            board["archived"] = True
            return self._save("boards", board)
        return board

    def restore_board(self, board_id, *, expected_version=None):
        board = self.get_board(board_id)
        self._check_version("boards", board_id, expected_version)
        if board.get("archived", False):
            board["archived"] = False
            return self._save("boards", board)
        return board

    def _validate_parent(self, board_id, parent_id, task_id=None):
        seen = {task_id} if task_id else set()
        current_id = parent_id
        while current_id is not None:
            if current_id in seen:
                raise ValueError("Task parent cycle is not allowed")
            seen.add(current_id)
            parent = self.get_task(current_id)
            if parent["board_id"] != board_id:
                raise ValueError("A subtask parent must be on the same board")
            current_id = parent["parent_id"]

    def _reopen_done_ancestors(self, parent_id):
        while parent_id is not None:
            parent = self.get_task(parent_id)
            if parent["status"] == "Done":
                parent["status"] = "To Do"
                self._save("tasks", parent)
            parent_id = parent["parent_id"]

    def create_task(self, board_id, title, *, parent_id=None):
        self.get_board(board_id)
        title = title.strip()
        if not title:
            raise ValueError("Task title is required")
        self._validate_parent(board_id, parent_id)
        task = self._save(
            "tasks",
            {
                "id": uuid.uuid4().hex,
                "board_id": board_id,
                "title": title,
                "status": "To Do",
                "priority": 3,
                "due_date": None,
                "parent_id": parent_id,
                "dependencies": [],
                "archived": False,
                "notes": "",
            },
        )
        self._reopen_done_ancestors(parent_id)
        return task

    def get_task(self, task_id):
        return self._get("tasks", task_id)

    def unmet_dependencies(self, task_id):
        task = self.get_task(task_id)
        return [dependency for dependency in
                (self.get_task(dependency_id) for dependency_id in task["dependencies"])
                if dependency["status"] != "Done"]

    def add_dependency(self, task_id, dependency_id, *, expected_version=None):
        task = self.get_task(task_id)
        self._check_version("tasks", task_id, expected_version)
        self.get_task(dependency_id)
        if task_id == dependency_id:
            raise ValueError("Dependency cycle is not allowed")
        if dependency_id in task["dependencies"]:
            return task
        if _reachable(dependency_id, task_id,
                      lambda current: self.get_task(current)["dependencies"]):
            raise ValueError("Dependency cycle is not allowed")
        task["dependencies"].append(dependency_id)
        return self._save("tasks", task)

    def remove_dependency(self, task_id, dependency_id, *, expected_version=None):
        task = self.get_task(task_id)
        self._check_version("tasks", task_id, expected_version)
        if dependency_id in task["dependencies"]:
            task["dependencies"].remove(dependency_id)
            return self._save("tasks", task)
        return task

    def _validate_status_change(self, task, status, old_status):
        if status not in ("To Do", "Doing", "Done"):
            raise ValueError("Task status must be To Do, Doing, or Done")
        if status in ("Doing", "Done") and status != old_status and any(
                self.get_task(item)["status"] != "Done" for item in task["dependencies"]):
            raise ValueError("Task has an unfinished dependency")
        if status == "Done":
            tasks = self.list_tasks(task["board_id"], include_archived=True)
            descendants = _descendant_ids(task["id"], tasks)
            if any(other["id"] in descendants and other["status"] != "Done" for other in tasks):
                raise ValueError("A parent cannot be Done with unfinished descendants")
            self._reject_invalid_subtasks(descendants | {task["id"]})

    def set_task_status(self, task_id, status, *, expected_version=None):
        task = self.get_task(task_id)
        self._check_version("tasks", task_id, expected_version)
        self._validate_status_change(task, status, task["status"])
        task["status"] = status
        saved = self._save("tasks", task)
        if status != "Done":
            self._reopen_done_ancestors(task["parent_id"])
        return saved

    def update_task(self, task_id, *, title=None, notes=None, priority=None,
                    due_date=_UNSET, parent_id=_UNSET, status=_UNSET,
                    dependencies=_UNSET, expected_version=None):
        task = self.get_task(task_id)
        self._check_version("tasks", task_id, expected_version)
        old_status = task["status"]
        if parent_id is not _UNSET:
            self._validate_parent(task["board_id"], parent_id, task_id)
            task["parent_id"] = parent_id
        if title is not None:
            if not isinstance(title, str) or not title.strip():
                raise ValueError("Task title is required")
            task["title"] = title.strip()
        if notes is not None:
            if not isinstance(notes, str):
                raise ValueError("Task notes must be Markdown text")
            task["notes"] = notes
        if priority is not None:
            if type(priority) is not int or not 1 <= priority <= 5:
                raise ValueError("Task priority must be an integer from 1 to 5")
            task["priority"] = priority
        if due_date is not _UNSET:
            if due_date is not None:
                if not isinstance(due_date, str) or len(due_date) != 10:
                    raise ValueError("Task due date must be YYYY-MM-DD")
                try:
                    parsed = date.fromisoformat(due_date)
                except ValueError as error:
                    raise ValueError("Task due date must be a valid YYYY-MM-DD date") from error
                if parsed.isoformat() != due_date:
                    raise ValueError("Task due date must be YYYY-MM-DD")
            task["due_date"] = due_date
        if dependencies is not _UNSET:
            if not isinstance(dependencies, list) or any(not isinstance(item, str)
                                                        for item in dependencies):
                raise ValueError("Dependencies must be a list of task IDs")
            if len(dependencies) != len(set(dependencies)):
                raise ValueError("Duplicate dependency is not allowed")
            for dependency_id in dependencies:
                if _reachable(dependency_id, task_id,
                              lambda current: self.get_task(current)["dependencies"]):
                    raise ValueError("Dependency cycle is not allowed")
            task["dependencies"] = dependencies
        if status is not _UNSET:
            self._validate_status_change(task, status, old_status)
            task["status"] = status
        saved = self._save("tasks", task)
        if task["status"] != "Done" and (parent_id is not _UNSET or old_status == "Done"):
            self._reopen_done_ancestors(task["parent_id"])
        return saved

    def list_tasks(self, board_id, *, include_archived=False):
        board = self.get_board(board_id)
        tasks = self._list("tasks", board_id)
        if board.get("archived", False) and not include_archived:
            return []
        return tasks if include_archived else [task for task in tasks if not task["archived"]]

    def board_review(self, board_id):
        """List active unfinished work on a board, including its remaining blockers."""
        tasks = self.list_tasks(board_id, include_archived=True)
        if self.get_board(board_id).get("archived", False):
            return []
        review = []
        for task in tasks:
            if task["archived"] or task["status"] == "Done":
                continue
            descendants = _descendant_ids(task["id"], tasks)
            unfinished_subtasks = [other for other in tasks
                                   if other["id"] in descendants
                                   and other["status"] != "Done"]
            review.append({"task": task,
                           "unfinished_dependencies": self.unmet_dependencies(task["id"]),
                           "unfinished_subtasks": unfinished_subtasks})
        return review

    def what_next(self, board_id=None, *, today=None):
        """Rank actionable tasks; ties use due date, title, then stable task ID."""
        today = today if today is not None else date.today()
        if board_id is not None:
            self.get_board(board_id)
        boards = [board for board in self.list_boards()
                  if board_id is None or board["id"] == board_id]
        suggestions = []
        for board in boards:
            tasks = self.list_tasks(board["id"], include_archived=True)
            for task in tasks:
                if (task["archived"] or task["status"] == "Done"
                        or any(other["status"] != "Done" for other in tasks
                               if other["id"] in _descendant_ids(task["id"], tasks))
                        or self.unmet_dependencies(task["id"])):
                    continue
                due = date.fromisoformat(task["due_date"]) if task["due_date"] else None
                due_bonus = 0
                if due is not None:
                    days = (due - today).days
                    if days < 0:
                        due_bonus = RANKING_WEIGHTS["overdue"]
                    elif days == 0:
                        due_bonus = RANKING_WEIGHTS["today"]
                    elif days <= 3:
                        due_bonus = RANKING_WEIGHTS["near_due"]
                components = {
                    "board_priority": RANKING_WEIGHTS["board_priority"] * board["priority"],
                    "task_priority": task["priority"],
                    "due_date": due_bonus,
                }
                suggestions.append({"task": task, "board": board,
                                    "score": sum(components.values()),
                                    "score_components": components})
        suggestions.sort(key=lambda item: (
            -item["score"], item["task"]["due_date"] or "9999-12-31",
            item["task"]["title"].casefold(), item["task"]["id"],
        ))
        return suggestions

    def archive_task(self, task_id, *, expected_version=None):
        task = self.get_task(task_id)
        self._check_version("tasks", task_id, expected_version)
        if not task["archived"]:
            task["archived"] = True
            return self._save("tasks", task)
        return task

    def restore_task(self, task_id, *, expected_version=None):
        task = self.get_task(task_id)
        self._check_version("tasks", task_id, expected_version)
        if task["archived"]:
            task["archived"] = False
            return self._save("tasks", task)
        return task

    def move_task_tree(self, task_id, destination_board_id, *, expected_version=None):
        root = self.get_task(task_id)
        self._check_version("tasks", task_id, expected_version)
        self.get_board(destination_board_id)
        if root["board_id"] == destination_board_id:
            return root

        tasks = self.list_tasks(root["board_id"], include_archived=True)
        descendants = _descendant_ids(task_id, tasks) | {task_id}
        self._reject_invalid_subtasks(descendants)
        moved = []
        for task in tasks:
            if task["id"] in descendants:
                task["board_id"] = destination_board_id
                if task["id"] == task_id:
                    task["parent_id"] = None
                moved.append(task)

        staged = []
        replaced = []
        try:
            for task in moved:
                path = self.data_dir / "tasks" / f"{task['id']}.md"
                temporary = path.with_name(f"{path.name}.{uuid.uuid4().hex}.tmp")
                original = path.read_bytes()
                staged.append((path, temporary, original))
                _write_synced(temporary, _record_text(task).encode("utf-8"))
            with closing(sqlite3.connect(self.index_path)) as database, database:
                for path, temporary, original in staged:
                    temporary.replace(path)
                    replaced.append((path, original))
                _sync_directory(self.data_dir / "tasks")
                for task in moved:
                    database.execute(
                        "UPDATE records SET board_id = ?, payload = ? WHERE id = ? AND kind = 'tasks'",
                        (destination_board_id, json.dumps(task), task["id"]),
                    )
        except Exception:
            for path, original in reversed(replaced):
                recovery = path.with_name(f"{path.name}.{uuid.uuid4().hex}.tmp")
                _write_synced(recovery, original)
                recovery.replace(path)
            _sync_directory(self.data_dir / "tasks")
            raise
        finally:
            for _, temporary, _ in staged:
                temporary.unlink(missing_ok=True)
        return next(task for task in moved if task["id"] == task_id)

    def _markdown_snapshot(self):
        self._refresh_index()
        snapshot = {}
        for kind in ("boards", "tasks"):
            for path in (self.data_dir / kind).glob("*.md"):
                try:
                    snapshot[f"{kind}/{path.name}"] = path.read_bytes()
                except OSError:
                    continue  # Already reported as an invalid record.
        return snapshot

    def preview_changes(self, operations):
        """Stage explicit changes and return their exact proposed record results."""
        if not isinstance(operations, list) or not operations:
            raise ValueError("Operations must be a nonempty list")
        before = self._markdown_snapshot()
        skipped = {item["path"] for item in self.list_invalid_records()}
        with tempfile.TemporaryDirectory() as directory:
            staging = Path(directory)
            for relative, content in before.items():
                path = staging / relative
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(content)
            candidate = Crapboard(staging)
            for operation in operations:
                if not isinstance(operation, dict):
                    raise ValueError("Each operation must be an object")
                action = operation.get("action")
                if action in ("archive_board", "restore_board", "archive_task", "restore_task"):
                    key = "board_id" if action.endswith("board") else "task_id"
                    if set(operation) != {"action", key} or not isinstance(operation[key], str):
                        raise ValueError(f"{action} requires {key}")
                    getattr(candidate, action)(operation[key])
                elif action in ("update_board", "update_task"):
                    key = "board_id" if action == "update_board" else "task_id"
                    if (set(operation) != {"action", key, "changes"}
                            or not isinstance(operation[key], str)
                            or not isinstance(operation["changes"], dict)
                            or not operation["changes"]):
                        raise ValueError(f"{action} requires {key} and changes")
                    allowed = ({"name", "priority"} if action == "update_board" else
                               {"title", "notes", "priority", "due_date", "parent_id",
                                "status", "dependencies"})
                    if set(operation["changes"]) - allowed:
                        raise ValueError("Unknown update field")
                    getattr(candidate, action)(operation[key], **operation["changes"])
                else:
                    raise ValueError(f"Unsupported bulk action: {action}")
            after = candidate._markdown_snapshot()
        if before.keys() != after.keys():
            raise ValueError("Bulk changes cannot create or delete records")
        changes = []
        for relative in sorted(after):
            if after[relative] != before[relative]:
                changes.append({"kind": relative.split("/", 1)[0],
                                "before": _read_record(self.data_dir / relative),
                                "after": _read_record_from_bytes(after[relative]),
                                "path": relative,
                                "content": base64.b64encode(after[relative]).decode("ascii")})
        effects = []
        for operation in operations:
            if operation["action"] not in ("archive_board", "restore_board"):
                continue
            board_id = operation["board_id"]
            before_board = _read_record_from_bytes(before[f"boards/{board_id}.md"])
            after_board = _read_record_from_bytes(after[f"boards/{board_id}.md"])
            for relative in sorted(before):
                if not relative.startswith("tasks/") or relative in skipped:
                    continue
                old_task = _read_record_from_bytes(before[relative])
                if old_task["board_id"] != board_id:
                    continue
                new_task = _read_record_from_bytes(after[relative])
                was_hidden = before_board["archived"] or old_task["archived"]
                now_hidden = after_board["archived"] or new_task["archived"]
                if was_hidden != now_hidden:
                    effects.append({"kind": "tasks", "id": old_task["id"],
                                    "title": new_task["title"],
                                    "active_before": not was_hidden,
                                    "active_after": not now_hidden})
        preview_id = uuid.uuid4().hex
        preview_dir = self.data_dir / ".previews"
        preview_dir.mkdir(exist_ok=True)
        payload = {"snapshot": {path: hashlib.sha256(data).hexdigest()
                                for path, data in before.items()},
                   "changes": changes, "effects": effects}
        (preview_dir / f"{preview_id}.json").write_text(json.dumps(payload), encoding="utf-8")
        return {"preview_id": preview_id, "effects": effects,
                "changes": [{key: value for key, value in change.items()
                             if key not in ("path", "content")} for change in changes]}

    def commit_preview(self, preview_id, *, confirm=False):
        """Apply the exact previewed Markdown bytes, rolling back on a failed write."""
        if confirm is not True:
            raise ValueError("Explicit confirmation is required")
        if not isinstance(preview_id, str) or len(preview_id) != 32 or any(
                character not in "0123456789abcdef" for character in preview_id):
            raise ValueError("Unknown preview")
        preview_path = self.data_dir / ".previews" / f"{preview_id}.json"
        if not preview_path.exists():
            raise ValueError("Unknown preview")
        payload = json.loads(preview_path.read_text(encoding="utf-8"))
        before = self._markdown_snapshot()
        if {path: hashlib.sha256(data).hexdigest() for path, data in before.items()} != payload["snapshot"]:
            raise ConflictError("A record changed since this preview was created")
        replaced = []
        try:
            for change in payload["changes"]:
                path = self.data_dir / change["path"]
                temporary = path.with_name(f"{path.name}.{uuid.uuid4().hex}.tmp")
                try:
                    _write_synced(temporary, base64.b64decode(change["content"]))
                    temporary.replace(path)
                    replaced.append(path)
                finally:
                    temporary.unlink(missing_ok=True)
            for directory in {path.parent for path in replaced}:
                _sync_directory(directory)
            self.rebuild_index()
            changed = {change["path"] for change in payload["changes"]}
            for item in self.list_invalid_records():
                if item["path"] in changed:
                    raise ValueError(f"Invalid Markdown record: {item['path']}: {item['reason']}")
        except Exception:
            for path in reversed(replaced):
                recovery = path.with_name(f"{path.name}.{uuid.uuid4().hex}.tmp")
                _write_synced(recovery, before[str(path.relative_to(self.data_dir))])
                recovery.replace(path)
            for directory in {path.parent for path in replaced}:
                _sync_directory(directory)
            self.rebuild_index()
            raise
        preview_path.unlink()
        return {"effects": payload["effects"],
                "changes": [{key: value for key, value in change.items()
                             if key not in ("path", "content")}
                            for change in payload["changes"]]}


def _read_record_from_bytes(content):
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / "record.md"
        path.write_bytes(content)
        return _read_record(path)


def _coordinated(method):
    """Serialize service calls across threads and processes sharing one data directory."""
    @wraps(method)
    def wrapped(self, *args, **kwargs):
        with self._thread_lock:
            outer = self._lock_depth == 0
            if outer:
                database = sqlite3.connect(self._lock_path, timeout=30)
                try:
                    database.execute("BEGIN IMMEDIATE")
                except Exception:
                    database.close()
                    raise
            self._lock_depth += 1
            try:
                return method(self, *args, **kwargs)
            finally:
                self._lock_depth -= 1
                if outer:
                    database.rollback()
                    database.close()
    return wrapped


for _method_name in (
        "rebuild_index", "list_invalid_records", "record_version", "create_board", "get_board",
        "update_board", "list_boards", "archive_board", "restore_board", "create_task", "get_task",
        "unmet_dependencies", "add_dependency", "remove_dependency", "set_task_status",
        "update_task", "list_tasks", "board_review", "what_next", "archive_task",
        "restore_task", "move_task_tree", "preview_changes", "commit_preview"):
    setattr(Crapboard, _method_name, _coordinated(getattr(Crapboard, _method_name)))
