"""Local MCP stdio adapter for the public task board service."""

import argparse
import json
import os
import sys

from .service import ConflictError, Crapboard


def _tool(name, description, properties=None, required=()):
    return {"name": name, "description": description,
            "inputSchema": {"type": "object", "properties": properties or {},
                            "required": list(required), "additionalProperties": False}}


BOARD_ID = {"board_id": {"type": "string", "description": "Stable board ID"}}
TASK_ID = {"task_id": {"type": "string", "description": "Stable task ID"}}
VERSION = {"expected_version": {"type": "string", "description": "Version returned by a read"}}
PRIORITY = {"priority": {"type": "integer", "description": "Priority from 1 to 5"}}

READ_TOOLS = [
    _tool("list_boards", "List active boards, or include archived boards when requested.",
          {"include_archived": {"type": "boolean", "default": False}}),
    _tool("get_board", "Get one board by stable ID, including an archived board.", BOARD_ID,
          ("board_id",)),
    _tool("list_tasks", "List active tasks on a board, or include archived tasks when requested.",
          {**BOARD_ID, "include_archived": {"type": "boolean", "default": False}},
          ("board_id",)),
    _tool("get_task", "Get one task by stable ID, including an archived task.", TASK_ID,
          ("task_id",)),
    _tool("unmet_dependencies", "Get unfinished prerequisites that block a task.", TASK_ID,
          ("task_id",)),
    _tool("board_review", "Review all active unfinished work on a board with blocker explanations.",
          BOARD_ID, ("board_id",)),
    _tool("what_next", "Get ranked actionable tasks and score factors, across boards or on one board.",
          BOARD_ID),
    _tool("list_invalid_records", "List Markdown records that need repair, with file path and reason. "
          "They, and tasks linked to them, are missing from the results of every other tool."),
]

WRITE_TOOLS = [
    _tool("create_board", "Create one board on an explicit request.",
          {"name": {"type": "string"}}, ("name",)),
    _tool("update_board", "Update one board using its current version.",
          {**BOARD_ID, **VERSION, "name": {"type": "string"}, **PRIORITY},
          ("board_id", "expected_version")),
    _tool("create_task", "Create one task or subtask on an explicit request.",
          {**BOARD_ID, "title": {"type": "string"}, "parent_id": {"type": "string"}},
          ("board_id", "title")),
    _tool("update_task", "Update one task using its current version.",
          {**TASK_ID, **VERSION, "title": {"type": "string"},
           "notes": {"type": "string"}, **PRIORITY,
           "due_date": {"type": ["string", "null"]},
           "parent_id": {"type": ["string", "null"]},
           "status": {"type": "string"},
           "dependencies": {"type": "array", "items": {"type": "string"}}},
          ("task_id", "expected_version")),
    _tool("preview_changes", "Preview bulk edits or archive actions without changing records.",
          {"operations": {"type": "array", "items": {"type": "object"}}},
          ("operations",)),
    _tool("commit_preview", "Apply a preview only with explicit confirmation.",
          {"preview_id": {"type": "string"}, "confirm": {"type": "boolean"}},
          ("preview_id", "confirm")),
]


def _read(service, name, arguments):
    if name == "list_boards":
        return service.list_boards(include_archived=arguments.get("include_archived", False))
    if name == "get_board":
        board_id = arguments["board_id"]
        return {**service.get_board(board_id),
                "version": service.record_version("boards", board_id)}
    if name == "list_tasks":
        return service.list_tasks(arguments["board_id"],
                                  include_archived=arguments.get("include_archived", False))
    if name == "get_task":
        task_id = arguments["task_id"]
        return {**service.get_task(task_id),
                "version": service.record_version("tasks", task_id)}
    if name == "unmet_dependencies":
        return service.unmet_dependencies(arguments["task_id"])
    if name == "board_review":
        return service.board_review(arguments["board_id"])
    if name == "what_next":
        return service.what_next(arguments.get("board_id"))
    if name == "list_invalid_records":
        return service.list_invalid_records()
    raise ValueError(f"Unknown tool: {name}")


def _write(service, name, arguments):
    if name == "create_board":
        record = service.create_board(arguments["name"])
        kind = "boards"
    elif name == "update_board":
        record = service.update_board(arguments["board_id"], **{
            key: value for key, value in arguments.items() if key != "board_id"})
        kind = "boards"
    elif name == "create_task":
        record = service.create_task(arguments["board_id"], arguments["title"],
                                     parent_id=arguments.get("parent_id"))
        kind = "tasks"
    elif name == "update_task":
        record = service.update_task(arguments["task_id"], **{
            key: value for key, value in arguments.items() if key != "task_id"})
        kind = "tasks"
    elif name == "preview_changes":
        return service.preview_changes(arguments["operations"])
    elif name == "commit_preview":
        return service.commit_preview(arguments["preview_id"], confirm=arguments["confirm"])
    else:
        raise ValueError(f"Unknown tool: {name}")
    return {**record, "version": service.record_version(kind, record["id"])}


def _call(service, params):
    name = params.get("name")
    tool = next((item for item in READ_TOOLS + WRITE_TOOLS if item["name"] == name), None)
    if tool is None:
        return {"content": [{"type": "text", "text": f"Unknown tool: {name}"}], "isError": True}
    arguments = params.get("arguments", {})
    schema = tool["inputSchema"]
    if not isinstance(arguments, dict):
        error = "Tool arguments must be an object"
    elif missing := set(schema["required"]) - set(arguments):
        error = f"Missing required argument: {sorted(missing)[0]}"
    elif extra := set(arguments) - set(schema["properties"]):
        error = f"Unknown argument: {sorted(extra)[0]}"
    else:
        error = None
        for key, value in arguments.items():
            expected = schema["properties"][key]["type"]
            allowed = expected if isinstance(expected, list) else [expected]
            valid = any((item == "string" and isinstance(value, str)
                         or item == "boolean" and type(value) is bool
                         or item == "integer" and type(value) is int
                         or item == "null" and value is None
                         or item == "array" and isinstance(value, list)
                         and all(isinstance(element, dict if schema["properties"][key]
                                                .get("items", {}).get("type") == "object" else str)
                                 for element in value))
                        for item in allowed)
            if not valid:
                error = f"{key} must be a {expected}"
                break
    if error:
        return {"content": [{"type": "text", "text": error}], "isError": True}
    try:
        instance = service() if callable(service) else service
        value = (_write(instance, name, arguments) if tool in WRITE_TOOLS
                 else _read(instance, name, arguments))
    except ConflictError as exc:
        if name == "commit_preview":
            return {"content": [{"type": "text", "text": str(exc)}], "isError": True}
        kind = "boards" if name == "update_board" else "tasks"
        record_id = arguments["board_id" if kind == "boards" else "task_id"]
        current_version = instance.record_version(kind, record_id)
        return {"content": [{"type": "text", "text": str(exc)}],
                "structuredContent": {"error": str(exc), "id": record_id,
                                      "current_version": current_version}, "isError": True}
    except (ValueError, KeyError) as exc:
        return {"content": [{"type": "text", "text": str(exc)}], "isError": True}
    structured = {"items": value} if isinstance(value, list) else value
    return {"content": [{"type": "text", "text": json.dumps(value)}],
            "structuredContent": structured, "isError": False}


def serve(service, input_stream=sys.stdin, output_stream=sys.stdout):
    """Handle newline-delimited JSON-RPC MCP messages until the client closes stdin."""
    initialized = False
    for line in input_stream:
        request = None
        try:
            request = json.loads(line)
            if not isinstance(request, dict) or request.get("jsonrpc") != "2.0":
                raise ValueError("Expected JSON-RPC 2.0 request")
            if "id" not in request:
                continue
            method = request.get("method")
            if method == "initialize":
                initialized = True
                requested = request.get("params", {}).get("protocolVersion")
                supported = ("2024-11-05", "2025-03-26", "2025-06-18")
                version = requested if requested in supported else "2025-06-18"
                result = {"protocolVersion": version, "capabilities": {"tools": {}},
                          "serverInfo": {"name": "crapboard", "version": "0.1.0"}}
            elif not initialized:
                raise ValueError("Initialize the MCP connection first")
            elif method == "tools/list":
                result = {"tools": READ_TOOLS + WRITE_TOOLS}
            elif method == "tools/call":
                result = _call(service, request.get("params", {}))
            elif method == "ping":
                result = {}
            else:
                response = {"jsonrpc": "2.0", "id": request["id"],
                            "error": {"code": -32601, "message": f"Method not found: {method}"}}
                output_stream.write(json.dumps(response) + "\n")
                output_stream.flush()
                continue
            response = {"jsonrpc": "2.0", "id": request["id"], "result": result}
        except (ValueError, KeyError, TypeError) as exc:
            response = {"jsonrpc": "2.0", "id": request.get("id") if isinstance(request, dict)
                        else None, "error": {"code": -32600, "message": str(exc)}}
        output_stream.write(json.dumps(response) + "\n")
        output_stream.flush()


def main():
    parser = argparse.ArgumentParser(description="Run the local crapboard MCP stdio server")
    parser.add_argument("--data-dir", default=os.environ.get("CRAPBOARD_DATA_DIR"))
    args = parser.parse_args()
    if not args.data_dir:
        parser.error("Set --data-dir or CRAPBOARD_DATA_DIR")
    serve(lambda: Crapboard(args.data_dir))


if __name__ == "__main__":
    main()
