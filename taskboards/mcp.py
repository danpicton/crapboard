"""Local MCP stdio adapter for the public task board service."""

import argparse
import json
import os
import sys

from .service import TaskBoards


def _tool(name, description, properties=None, required=()):
    return {"name": name, "description": description,
            "inputSchema": {"type": "object", "properties": properties or {},
                            "required": list(required), "additionalProperties": False}}


BOARD_ID = {"board_id": {"type": "string", "description": "Stable board ID"}}
TASK_ID = {"task_id": {"type": "string", "description": "Stable task ID"}}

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
]


def _read(service, name, arguments):
    if name == "list_boards":
        return service.list_boards(include_archived=arguments.get("include_archived", False))
    if name == "get_board":
        return service.get_board(arguments["board_id"])
    if name == "list_tasks":
        return service.list_tasks(arguments["board_id"],
                                  include_archived=arguments.get("include_archived", False))
    if name == "get_task":
        return service.get_task(arguments["task_id"])
    if name == "unmet_dependencies":
        return service.unmet_dependencies(arguments["task_id"])
    if name == "board_review":
        return service.board_review(arguments["board_id"])
    if name == "what_next":
        return service.what_next(arguments.get("board_id"))
    raise ValueError(f"Unknown tool: {name}")


def _call(service, params):
    name = params.get("name")
    tool = next((item for item in READ_TOOLS if item["name"] == name), None)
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
            if (expected == "string" and not isinstance(value, str)
                    or expected == "boolean" and type(value) is not bool):
                error = f"{key} must be a {expected}"
                break
    if error:
        return {"content": [{"type": "text", "text": error}], "isError": True}
    try:
        value = _read(service() if callable(service) else service, name, arguments)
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
                          "serverInfo": {"name": "taskboards", "version": "0.1.0"}}
            elif not initialized:
                raise ValueError("Initialize the MCP connection first")
            elif method == "tools/list":
                result = {"tools": READ_TOOLS}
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
    parser = argparse.ArgumentParser(description="Run the local task boards MCP stdio server")
    parser.add_argument("--data-dir", default=os.environ.get("TASKBOARDS_DATA_DIR"))
    args = parser.parse_args()
    if not args.data_dir:
        parser.error("Set --data-dir or TASKBOARDS_DATA_DIR")
    serve(lambda: TaskBoards(args.data_dir))


if __name__ == "__main__":
    main()
