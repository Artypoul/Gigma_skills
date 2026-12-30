"""Stdio MCP transport for the local Feedback tools."""
import json
from pathlib import Path
import sys


EMPTY_LISTS = {
    "prompts/list": "prompts",
    "resources/list": "resources",
    "resources/templates/list": "resourceTemplates",
}


class RpcError(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


def text_result(text, *, is_error=False):
    return {"content": [{"type": "text", "text": text}], "isError": is_error}


def validated_arguments(schema, arguments):
    for name in schema["required"]:
        if name not in arguments:
            raise ValueError(f"Missing argument: {name}")
    selected = {}
    for name, field in schema["properties"].items():
        if name not in arguments:
            continue
        value = arguments[name]
        if field.get("type") == "object":
            if not isinstance(value, dict):
                raise ValueError(f"Argument {name} must be an object")
            selected[name] = value
            continue
        nullable = any(variant.get("type") == "null" for variant in field.get("anyOf", ()))
        if nullable and isinstance(value, str):
            try:
                parsed = json.loads(value)
            except json.JSONDecodeError:
                pass
            else:
                # Preserve the previous SDK's JSON parsing for nullable text arguments.
                if parsed is None or isinstance(parsed, (dict, list)):
                    value = parsed
        if not isinstance(value, str) and not (value is None and nullable):
            raise ValueError(f"Argument {name} must be a string" + (" or null" if nullable else ""))
        if "enum" in field and value not in field["enum"]:
            raise ValueError(f"Invalid value for argument {name}")
        selected[name] = value
    return selected


def call_tool(params, specifications, handlers):
    name = params.get("name")
    arguments = params.get("arguments")
    if not isinstance(name, str) or (arguments is not None and not isinstance(arguments, dict)):
        raise RpcError(-32602, "Expected a tool name and an arguments object")
    spec = specifications.get(name)
    if spec is None:
        return text_result(f"Unknown tool: {name}", is_error=True)
    try:
        result = handlers[name](**validated_arguments(spec["inputSchema"], arguments or {}))
        contents = result if isinstance(result, str) else json.dumps(result, ensure_ascii=False, indent=2)
        response = text_result(contents)
        if "outputSchema" in spec:
            response["structuredContent"] = {"result": result} if isinstance(result, str) else result
        return response
    except Exception as error:
        # A failed MCP call is not a denial in Codex. Reject malformed hook
        # arguments explicitly and never echo the event or exception to the model.
        if name == "check_feedback_action":
            return text_result(json.dumps({"hookSpecificOutput": {
                "hookEventName": "PreToolUse", "permissionDecision": "deny",
                "permissionDecisionReason": "Feedback: invalid PreToolUse event. Check hook configuration.",
            }}))
        return text_result(f"Error executing tool {name}: {error}", is_error=True)


def validate_metadata(params):
    meta = params.get("_meta")
    if meta is not None:
        if not isinstance(meta, dict):
            raise RpcError(-32602, "Expected a _meta object")
        token = meta.get("progressToken")
        if token is not None and type(token) not in (int, str):
            raise RpcError(-32602, "Invalid progress token")
    task = params.get("task")
    if task is not None:
        if not isinstance(task, dict):
            raise RpcError(-32602, "Expected a task metadata object")
        ttl = task.get("ttl")
        if ttl is not None and type(ttl) is not int:
            raise RpcError(-32602, "Invalid task TTL")


def dispatch(method, params, initialized, contract, specifications, handlers):
    if method == "ping":
        return {}
    if method == "initialize":
        version = params.get("protocolVersion")
        client = params.get("clientInfo")
        capabilities = params.get("capabilities")
        if (type(version) not in (str, int) or not isinstance(capabilities, dict)
                or not isinstance(client, dict) or not isinstance(client.get("name"), str)
                or not isinstance(client.get("version"), str)):
            raise RpcError(-32602, "Invalid initialization parameters")
        for name in ("experimental", "sampling", "elicitation", "roots", "tasks"):
            capability = capabilities.get(name)
            if capability is not None and not isinstance(capability, dict):
                raise RpcError(-32602, f"Invalid client capability: {name}")
        list_changed = (capabilities.get("roots") or {}).get("listChanged")
        if list_changed is not None and not isinstance(list_changed, bool):
            raise RpcError(-32602, "Invalid roots listChanged capability")
        response = contract["initialize"]
        negotiated = version if version in contract["protocolVersions"] else response["protocolVersion"]
        return {**response, "protocolVersion": negotiated}
    if not initialized:
        raise RpcError(-32600, "Received request before initialization was complete")
    if method == "tools/list" or method in EMPTY_LISTS:
        cursor = params.get("cursor")
        if cursor is not None and not isinstance(cursor, str):
            raise RpcError(-32602, "Invalid list cursor")
        return contract["toolList"] if method == "tools/list" else {EMPTY_LISTS[method]: []}
    if method == "tools/call":
        return call_tool(params, specifications, handlers)
    if method == "resources/read":
        raise RpcError(-32602, "Unknown resource")
    if method == "prompts/get":
        raise RpcError(-32602, "Unknown prompt")
    raise RpcError(-32601, f"Method not found: {method}")


def unique_object(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("Duplicate JSON object key")
    return result


def invalid_constant(token):
    raise ValueError(f"Invalid JSON constant: {token}")


def run(handlers):
    contract = json.loads(Path(__file__).with_name("stdio_contract.json").read_text(encoding="utf-8"))
    specifications = {tool["name"]: tool for tool in contract["toolList"]["tools"]}
    if specifications.keys() != handlers.keys():
        raise RuntimeError("Feedback tool contract differs from its registered handlers")

    initialized = False
    for line in sys.stdin.buffer:
        request_id = None
        try:
            try:
                text = line.decode("utf-8")
                request = json.loads(text, object_pairs_hook=unique_object, parse_constant=invalid_constant)
                if "\\u" in text:
                    # JSON escapes can decode to lone surrogates that cannot be stored as UTF-8.
                    json.dumps(request, ensure_ascii=False).encode("utf-8")
            except (ValueError, RecursionError) as error:
                raise RpcError(-32700, "Parse error") from error
            if not isinstance(request, dict) or request.get("jsonrpc") != "2.0":
                raise RpcError(-32600, "Invalid request")
            if "method" not in request and ("result" in request or "error" in request):
                continue
            method = request.get("method")
            if not isinstance(method, str):
                raise RpcError(-32600, "Invalid method")
            if "id" not in request:
                continue
            if type(request["id"]) not in (int, str):
                raise RpcError(-32600, "Invalid request ID")
            request_id = request["id"]
            params = request.get("params")
            if params is not None and not isinstance(params, dict):
                raise RpcError(-32602, "Expected a parameters object")
            params = {} if params is None else params
            validate_metadata(params)
            result = dispatch(method, params, initialized, contract, specifications, handlers)
            initialized = initialized or method == "initialize"
            payload = {"result": result}
        except RpcError as error:
            payload = {"error": {"code": error.code, "message": str(error)}}

        message = {"jsonrpc": "2.0", "id": request_id, **payload}
        try:
            sys.stdout.buffer.write((json.dumps(message, separators=(",", ":")) + "\n").encode("utf-8"))
            sys.stdout.buffer.flush()
        except BrokenPipeError:
            return
