"""Public board and task operations backed by Markdown records."""

import json
import sqlite3
import uuid
from pathlib import Path


def _record_text(record):
    metadata = {key: value for key, value in record.items() if key != "notes"}
    lines = ["---"]
    lines.extend(f"{key}: {json.dumps(value)}" for key, value in metadata.items())
    lines.extend(["---", record.get("notes", "")])
    return "\n".join(lines).rstrip() + "\n"


def _read_record(path):
    lines = path.read_text(encoding="utf-8").splitlines()
    if not lines or lines[0] != "---":
        raise ValueError(f"Invalid Markdown record: {path}")
    try:
        end = lines.index("---", 1)
        metadata = dict(line.split(": ", 1) for line in lines[1:end])
        record = {key: json.loads(value) for key, value in metadata.items()}
    except (ValueError, json.JSONDecodeError) as error:
        raise ValueError(f"Invalid Markdown record: {path}") from error
    record["notes"] = "\n".join(lines[end + 1 :]).strip("\n")
    return record


class TaskBoards:
    """Single-user application service; callers use stable IDs."""

    def __init__(self, data_dir):
        self.data_dir = Path(data_dir).expanduser().resolve()
        (self.data_dir / "boards").mkdir(parents=True, exist_ok=True)
        (self.data_dir / "tasks").mkdir(parents=True, exist_ok=True)
        self.index_path = self.data_dir / "index.sqlite3"
        self.rebuild_index()

    def rebuild_index(self):
        with sqlite3.connect(self.index_path) as database:
            database.execute("DROP TABLE IF EXISTS records")
            database.execute(
                "CREATE TABLE records (id TEXT PRIMARY KEY, kind TEXT NOT NULL, "
                "board_id TEXT, payload TEXT NOT NULL)"
            )
            for kind in ("boards", "tasks"):
                for path in sorted((self.data_dir / kind).glob("*.md")):
                    record = _read_record(path)
                    database.execute(
                        "INSERT INTO records VALUES (?, ?, ?, ?)",
                        (
                            record["id"],
                            kind,
                            record.get("board_id"),
                            json.dumps(record),
                        ),
                    )

    def _save(self, kind, record):
        path = self.data_dir / kind / f"{record['id']}.md"
        temporary = path.with_suffix(".tmp")
        temporary.write_text(_record_text(record), encoding="utf-8")
        temporary.replace(path)
        with sqlite3.connect(self.index_path) as database:
            database.execute(
                "INSERT OR REPLACE INTO records VALUES (?, ?, ?, ?)",
                (record["id"], kind, record.get("board_id"), json.dumps(record)),
            )
        return record

    def _get(self, kind, record_id):
        with sqlite3.connect(self.index_path) as database:
            row = database.execute(
                "SELECT payload FROM records WHERE id = ? AND kind = ?", (record_id, kind)
            ).fetchone()
        if row is None:
            raise KeyError(record_id)
        return json.loads(row[0])

    def _list(self, kind, board_id=None):
        query = "SELECT payload FROM records WHERE kind = ?"
        arguments = [kind]
        if board_id is not None:
            query += " AND board_id = ?"
            arguments.append(board_id)
        query += " ORDER BY rowid"
        with sqlite3.connect(self.index_path) as database:
            return [json.loads(row[0]) for row in database.execute(query, arguments)]

    def create_board(self, name):
        name = name.strip()
        if not name:
            raise ValueError("Board name is required")
        return self._save(
            "boards", {"id": uuid.uuid4().hex, "name": name, "priority": 3, "notes": ""}
        )

    def get_board(self, board_id):
        return self._get("boards", board_id)

    def update_board(self, board_id, *, name=None, priority=None):
        board = self.get_board(board_id)
        if name is not None:
            if not isinstance(name, str) or not name.strip():
                raise ValueError("Board name is required")
            board["name"] = name.strip()
        if priority is not None:
            if type(priority) is not int or not 1 <= priority <= 5:
                raise ValueError("Board priority must be an integer from 1 to 5")
            board["priority"] = priority
        return self._save("boards", board)

    def list_boards(self):
        return self._list("boards")

    def create_task(self, board_id, title):
        self.get_board(board_id)
        title = title.strip()
        if not title:
            raise ValueError("Task title is required")
        return self._save(
            "tasks",
            {
                "id": uuid.uuid4().hex,
                "board_id": board_id,
                "title": title,
                "status": "To Do",
                "priority": 3,
                "due_date": None,
                "parent_id": None,
                "dependencies": [],
                "archived": False,
                "notes": "",
            },
        )

    def get_task(self, task_id):
        return self._get("tasks", task_id)

    def list_tasks(self, board_id):
        self.get_board(board_id)
        return self._list("tasks", board_id)
