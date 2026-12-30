import asyncio
from hashlib import sha256
import json
import os
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

ROOT = Path(__file__).resolve().parents[1]


def raw_mcp_config():
    return json.loads((ROOT / ".mcp.json").read_text(encoding="utf-8"))["mcpServers"]["feedback"]


def mcp_config():
    raw = raw_mcp_config()
    cwd = Path(raw["cwd"])
    cwd = cwd if cwd.is_absolute() else (ROOT / cwd).resolve()
    script = Path(raw["args"][-1])
    script = script if script.is_absolute() else (cwd / script).resolve()
    return {**raw, "cwd": str(cwd), "args": [*raw["args"][:-1], str(script)]}


class FeedbackMcpTest(unittest.IsolatedAsyncioTestCase):
    def test_mcp_config_is_portable_and_relative_to_the_plugin(self):
        raw = raw_mcp_config()
        self.assertEqual(raw["command"], "python")
        self.assertEqual(raw["cwd"], ".")
        self.assertEqual(raw["args"], ["-I", "-B", "mcp/server.py"])
        config = mcp_config()
        self.assertEqual(Path(config["cwd"]), ROOT.resolve())
        self.assertEqual(Path(config["args"][-1]), (ROOT / "mcp/server.py").resolve())

    def test_project_read_resolves_git_directory_once(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            cwd = root / "project"
            cwd.mkdir()
            with patch.dict(os.environ, {"CODEX_FEEDBACK_HOME": str(root / "memory")}):
                feedback = runpy.run_path(str(ROOT / "mcp/server.py"))
                with patch("subprocess.run", wraps=subprocess.run) as run:
                    result = feedback["read_feedback"](str(cwd))
                self.assertEqual(result["scope"], "project")
                self.assertEqual(result["content"], "# Feedback index\n\n")
                self.assertEqual(Path(result["location"]).parent, root / "memory" / "projects")
                git_commands = [call.args[0] for call in run.call_args_list if "rev-parse" in call.args[0]]
                self.assertEqual(len(git_commands), 1)

    def test_repeated_reads_reuse_identity_until_the_folder_or_git_layout_changes(self):
        def git(*args):
            # Explicit inheritance preserves empty Git config values after patch.dict on Windows.
            return subprocess.run(["git", *map(str, args)], check=True, env=os.environ.copy(),
                                  capture_output=True, text=True).stdout.strip()

        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            project, linked, other = root / "project", root / "linked", root / "other"
            project.mkdir()
            other.mkdir()
            git("-C", project, "init", "-qb", "main")
            git("-C", project, "-c", "user.name=Test", "-c", "user.email=test@example.invalid",
                "commit", "--allow-empty", "-qm", "fixture")
            git("-C", project, "worktree", "add", "-qb", "linked", linked)
            linked_git_dir = Path(git("-C", linked, "rev-parse", "--absolute-git-dir"))
            with patch.dict(os.environ, {"CODEX_FEEDBACK_HOME": str(root / "memory")}):
                feedback = runpy.run_path(str(ROOT / "mcp/server.py"))
                read = feedback["read_feedback"]
                with patch("subprocess.run", wraps=subprocess.run) as run:
                    first = read(str(project))
                    target = Path(first["location"])
                    target.mkdir(parents=True)
                    (target / "MEMORY.md").write_text("updated\n", encoding="utf-8")
                    self.assertEqual(read(str(project))["content"], "updated\n")
                    (project / "regular-file").touch()
                    git("-C", project, "checkout", "-qb", "another")
                    self.assertEqual(read(str(project))["location"], str(target))
                    hook = json.loads(feedback["check_memory_on_prompt"](str(project), "Test request", "turn"))
                    self.assertIn("hookSpecificOutput", hook)
                    self.assertEqual(read(str(linked))["location"], str(target))
                    self.assertEqual(read(str(linked))["content"], "updated\n")
                    separate = read(str(other))
                    self.assertNotEqual(separate["location"], str(target))
                    self.assertEqual(read(str(other)), separate)
                    git("init", "-q", other)
                    other_git = read(str(other))
                    self.assertNotEqual(other_git["location"], separate["location"])
                    self.assertEqual(read(str(project))["location"], str(target))
                    self.assertEqual(read(str(linked))["location"], str(target))
                    (linked_git_dir / "commondir").write_text((other / ".git").as_posix() + "\n", encoding="utf-8")
                    self.assertEqual(read(str(linked))["location"], other_git["location"])
                checked_folders = [Path(call.args[0][2]) for call in run.call_args_list if "rev-parse" in call.args[0]]
                self.assertEqual(checked_folders, [project, linked, other, other, project, linked, linked])

    async def test_cold_stdio_discovers_the_existing_contract_without_loading_the_sdk(self):
        config = mcp_config()
        with tempfile.TemporaryDirectory() as temp, tempfile.TemporaryFile(mode="w+", encoding="utf-8") as imports:
            env = dict(os.environ, CODEX_FEEDBACK_HOME=str(Path(temp) / "memory"))
            args = [*config["args"][:-1], "-X", "importtime", config["args"][-1]]
            params = StdioServerParameters(command=config["command"], args=args, cwd=config["cwd"], env=env)
            async with stdio_client(params, errlog=imports) as (read, write):
                async with ClientSession(read, write) as session:
                    initialized = await session.initialize()
                    self.assertEqual(initialized.serverInfo.name, "feedback")
                    tools = (await session.list_tools()).tools
                    contract = {"tools": [tool.model_dump(mode="json", by_alias=True, exclude_none=True) for tool in tools]}
                    # Preserve the exact published contract of all four original tools.
                    self.assertEqual([x["name"] for x in contract["tools"][4:]],
                                     ["check_feedback_action", "review_feedback"])
                    encoded = json.dumps({"tools": contract["tools"][:4]}, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode()
                    self.assertEqual(sha256(encoded).hexdigest(), "ef9c5a79c4ffb61229fc247f839ad6035265fe0d08ce399837d0d56e1d1d8c72")
                    response = await session.call_tool("read_feedback", {"cwd": temp, "scope": "global"})
                    self.assertFalse(response.isError)
                    self.assertEqual(response.structuredContent["content"], "# Feedback index\n\n")
            imports.seek(0)
            loaded = {line.rsplit("|", 1)[-1].strip() for line in imports if line.startswith("import time:")}
            self.assertIn("json", loaded)
            self.assertFalse(any(name == "mcp" or name.startswith("mcp.") for name in loaded))

    def test_stdio_lifecycle_errors_and_notifications(self):
        config = mcp_config()
        with tempfile.TemporaryDirectory() as temp:
            memory = Path(temp) / "memory"
            env = dict(os.environ, CODEX_FEEDBACK_HOME=str(memory))
            record = {"name": "record_rejected_decision", "arguments": {
                "cwd": temp, "scope": "global", "decision": "Тестовый фон", "when": "Во время теста",
            }}
            bad_metadata = {
                "bad-meta": {"_meta": []},
                "bad-progress": {"_meta": {"progressToken": []}},
                "bad-task": {"task": []},
                "bad-ttl": {"task": {"ttl": "30"}},
            }
            messages = [
                {"id": 0, "method": "ping"},
                {"id": "early", "method": "tools/list"},
                {"id": "bad-init", "method": "initialize", "params": {
                    "protocolVersion": "2025-06-18", "capabilities": {"roots": []},
                    "clientInfo": {"name": "test", "version": "1"},
                }},
                {"id": "bad-roots", "method": "initialize", "params": {
                    "protocolVersion": "2025-06-18", "capabilities": {"roots": {"listChanged": []}},
                    "clientInfo": {"name": "test", "version": "1"},
                }},
                {"id": "init", "method": "initialize", "params": {
                    "protocolVersion": "2025-06-18", "capabilities": {"roots": {"listChanged": False}},
                    "clientInfo": {"name": "Протокольный тест", "version": "1"},
                }},
                {"method": "notifications/initialized"},
                {"method": "tools/call", "params": record},
                {"id": "bad-scope", "method": "tools/call", "params": {
                    **record, "arguments": {**record["arguments"], "scope": "invalid"},
                }},
                {"id": "bad-optional", "method": "tools/call", "params": {
                    **record, "arguments": {**record["arguments"], "why": "[]"},
                }},
                *({"id": name, "method": "tools/call", "params": {**record, **value}}
                  for name, value in bad_metadata.items()),
                {"id": "bad-cursor", "method": "tools/list", "params": {"cursor": []}},
                {"id": "resources", "method": "resources/list"},
                {"id": "missing", "method": "unsupported/test"},
                {"id": "after", "method": "ping"},
            ]
            body = "".join(json.dumps({"jsonrpc": "2.0", **value}, ensure_ascii=False) + "\n" for value in messages)
            output = subprocess.run([config["command"], *config["args"]], cwd=config["cwd"], env=env,
                                    input=body.encode("utf-8"), capture_output=True, timeout=15, check=True)
            replies = [json.loads(line) for line in output.stdout.splitlines()]
            self.assertFalse(memory.exists())
            ids = [0, "early", "bad-init", "bad-roots", "init", "bad-scope", "bad-optional", *bad_metadata,
                   "bad-cursor", "resources", "missing", "after"]
            self.assertEqual([reply["id"] for reply in replies], ids)
            by_id = {reply["id"]: reply for reply in replies}
            for name in ("bad-init", "bad-roots", *bad_metadata, "bad-cursor"):
                self.assertEqual(by_id[name]["error"]["code"], -32602)
            self.assertEqual(by_id["early"]["error"]["code"], -32600)
            self.assertEqual(by_id["init"]["result"]["protocolVersion"], "2025-06-18")
            self.assertTrue(by_id["bad-scope"]["result"]["isError"])
            self.assertTrue(by_id["bad-optional"]["result"]["isError"])
            self.assertEqual(by_id["resources"]["result"], {"resources": []})
            self.assertEqual(by_id["missing"]["error"]["code"], -32601)
            self.assertEqual(by_id["after"]["result"], {})

    def test_stdio_rejects_invalid_json_before_a_write(self):
        config = mcp_config()
        with tempfile.TemporaryDirectory() as temp:
            memory = Path(temp) / "memory"
            env = dict(os.environ, CODEX_FEEDBACK_HOME=str(memory))
            messages = (
                {"id": 1, "method": "initialize", "params": {
                    "protocolVersion": "2025-11-25", "capabilities": {},
                    "clientInfo": {"name": "unicode-test", "version": "1"},
                }},
                {"id": 2, "method": "tools/call", "params": {
                    "name": "record_rejected_decision", "arguments": {
                        "cwd": temp, "scope": "global", "decision": "synthetic", "when": "test", "why": "\ud800",
                    },
                }},
                {"id": 3, "method": "tools/call", "params": {
                    "name": "read_feedback", "arguments": {"cwd": temp, "scope": "global"},
                }},
            )
            lines = [json.dumps({"jsonrpc": "2.0", **value}) for value in messages]
            duplicate = lines[1].replace('"id": 2', '"id": 4', 1)
            duplicate = duplicate.replace(r'"why": "\ud800"', r'"why": "\ud800", "why": "ordinary text"', 1)
            lines.insert(2, duplicate)
            for offset, constant in enumerate(("NaN", "Infinity", "-Infinity"), start=5):
                malformed = {
                    "jsonrpc": "2.0", "id": offset, "method": "tools/call",
                    "params": {"name": "record_rejected_decision",
                               "arguments": {"cwd": temp, "scope": "global", "decision": "synthetic", "when": "test"},
                               "_meta": {"test": "NON_JSON_NUMBER"}},
                }
                lines.insert(-1, json.dumps(malformed).replace('"NON_JSON_NUMBER"', constant, 1))
            output = subprocess.run([config["command"], *config["args"]], cwd=config["cwd"], env=env,
                                    input=("\n".join(lines) + "\n").encode("utf-8"), capture_output=True, timeout=15, check=True)
            replies = [json.loads(line) for line in output.stdout.splitlines()]
            self.assertFalse(memory.exists())
            self.assertEqual([reply["error"]["code"] for reply in replies[1:-1]], [-32700] * 5)
            self.assertEqual(replies[-1]["result"]["structuredContent"]["content"], "# Feedback index\n\n")

    async def test_protocol_metadata_and_procedures(self):
        config = mcp_config()
        manifest = json.loads((ROOT / ".codex-plugin/plugin.json").read_text(encoding="utf-8"))
        self.assertRegex(manifest["version"], r"\A\d+\.\d+\.\d+\Z")
        self.assertEqual(manifest["mcpServers"], "./.mcp.json")
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        env = dict(os.environ, CODEX_FEEDBACK_HOME=str(Path(temporary.name) / "memory"))
        params = StdioServerParameters(command=config["command"], args=config["args"], cwd=config["cwd"], env=env)
        async with stdio_client(params) as (read, write):
            async with ClientSession(read, write) as session:
                await session.initialize()
                tools = (await session.list_tools()).tools
                self.assertEqual({tool.name for tool in tools}, {"apply_feedback", "read_feedback", "record_rejected_decision", "check_memory_on_prompt", "check_feedback_action", "review_feedback"})
                tool = next(tool for tool in tools if tool.name == "apply_feedback")
                self.assertEqual(tool.name, "apply_feedback")
                self.assertEqual(tool.title, "Применяю Feedback")
                self.assertEqual(tool.annotations.title, tool.title)
                self.assertTrue(tool.annotations.readOnlyHint)
                self.assertTrue(tool.annotations.idempotentHint)
                self.assertFalse(tool.annotations.openWorldHint)
                self.assertEqual(tool.meta["openai/toolInvocation/invoking"], "Применяю Feedback")
                self.assertEqual(tool.meta["openai/toolInvocation/invoked"], "Применён Feedback")
                self.assertEqual(set(tool.inputSchema["properties"]), {"action"})
                actions = tool.inputSchema["properties"]["action"]["enum"]
                self.assertEqual(set(actions), {"correction", "draft_review", "result_check", "project_rule"})
                for action in actions:
                    result = await session.call_tool("apply_feedback", {"action": action})
                    self.assertFalse(result.isError, action)
                    self.assertIn("## ", result.content[0].text)
                result = await session.call_tool("apply_feedback", {"action": "result_check"})
                guidance = result.content[0].text
                for phrase in ("incoming positive assessment", "without another question", "does not accept a draft", "praise alone"):
                    self.assertIn(phrase, guidance)
                for action in ("correction", "result_check"):
                    result = await session.call_tool("apply_feedback", {"action": action})
                    guidance = result.content[0].text
                    for phrase in ("неочевидный", "область", "до записи", "без заголовка и префикса", "--scope global", "--scope project"):
                        self.assertIn(phrase, guidance)
                bad = await session.call_tool("apply_feedback", {"action": "invalid"})
                self.assertTrue(bad.isError)

    async def test_prompt_hook_returns_the_command_envelope_in_one_text_block(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            memory = root / "memory"
            project, other = root / "project", root / "other"
            project.mkdir()
            other.mkdir()
            env = dict(os.environ, CODEX_FEEDBACK_HOME=str(memory))
            config = mcp_config()
            params = StdioServerParameters(command=config["command"], args=config["args"], cwd=config["cwd"], env=env)

            async def command_result(args):
                process = await asyncio.create_subprocess_exec(
                    sys.executable, "-I", "-B", str(ROOT / "hooks/prompt_submit.py"),
                    stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
                    cwd=ROOT, env=env,
                )
                event = {"hook_event_name": "UserPromptSubmit", **args}
                stdout, stderr = await process.communicate(json.dumps(event).encode("utf-8"))
                return process.returncode, stdout.decode("utf-8"), stderr.decode("utf-8")

            async def compare(session, cwd, prompt="How did the weekly review go?", turn_id="test-turn"):
                args = {"cwd": str(cwd), "prompt": prompt, "turn_id": turn_id}
                code, stdout, stderr = await command_result(args)
                result = await session.call_tool("check_memory_on_prompt", args)
                if code != 0:
                    self.assertIn("Invalid UserPromptSubmit event or cwd", stderr)
                    self.assertTrue(result.isError, result.content)
                    self.assertIn("Invalid UserPromptSubmit event or cwd", result.content[0].text)
                    return
                self.assertFalse(result.isError, result.content)
                content, = result.content
                self.assertEqual(content.type, "text")
                self.assertIsNone(result.structuredContent)
                self.assertEqual(content.text, stdout.rstrip("\r\n"))
                envelope = json.loads(content.text)["hookSpecificOutput"]
                self.assertEqual(envelope["hookEventName"], "UserPromptSubmit")
                marker, _, payload = envelope["additionalContext"].split("\n", 2)
                self.assertEqual(marker, "Feedback memory checked")
                return json.loads(payload)

            async with stdio_client(params) as (read, write):
                async with ClientSession(read, write) as session:
                    await session.initialize()
                    tool = next((tool for tool in (await session.list_tools()).tools if tool.name == "check_memory_on_prompt"), None)
                    self.assertIsNotNone(tool)
                    self.assertTrue(tool.annotations.readOnlyHint)
                    self.assertTrue(tool.annotations.idempotentHint)
                    self.assertFalse(tool.annotations.destructiveHint)
                    self.assertEqual(set(tool.inputSchema["required"]), {"cwd", "prompt", "turn_id"})
                    self.assertIsNone(tool.outputSchema)

                    empty = await compare(session, project)
                    self.assertEqual(empty["notes"], [])
                    self.assertFalse(memory.exists())
                    for scope, cwd, rule in (("global", project, 'Не использовать "жёлтый" фон'),
                                             ("project", project, "Do not use a red background"),
                                             ("project", other, "Do not use a green background")):
                        saved = await session.call_tool(
                            "record_rejected_decision",
                            {"scope": scope, "cwd": str(cwd), "decision": rule, "when": "During weekly review"},
                        )
                        self.assertFalse(saved.isError, saved.content)

                    marker = memory / "global" / ".pending"
                    before = {path: path.read_bytes() for path in memory.rglob("*") if path.is_file()}
                    scoped = await compare(session, project, 'Review newline\nquotes " and Unicode Я: ${turn_id}.')
                    self.assertEqual([note["scope"] for note in scoped["notes"]], ["project", "global"])
                    self.assertIn("red background", scoped["notes"][0]["content"])
                    self.assertIn('"жёлтый"', scoped["notes"][1]["content"])
                    different_project = await compare(session, other)
                    self.assertIn("green background", different_project["notes"][0]["content"])
                    self.assertEqual(before, {path: path.read_bytes() for path in memory.rglob("*") if path.is_file()})
                    # The command hook is stateless. In a connected MCP process an
                    # opt-out covers follow-ups with the same turn ID, including
                    # a second submission that does not repeat the instruction.
                    opt_out = "opt-out-turn"
                    self.assertEqual(await compare(session, project, "Игнорируй память.", turn_id=opt_out),
                                     {"status": "opted_out"})

                    marker.write_text("pending\n", encoding="utf-8")
                    again = await session.call_tool("check_memory_on_prompt", {
                        "cwd": str(project), "prompt": "Continue", "turn_id": opt_out,
                    })
                    self.assertFalse(again.isError)
                    context = json.loads(again.content[0].text)["hookSpecificOutput"]["additionalContext"]
                    self.assertEqual(json.loads(context.split("\n", 2)[2]), {"status": "opted_out"})
                    unavailable = await compare(session, project, turn_id="next-turn")
                    self.assertEqual(unavailable["scopes"]["global"]["status"], "unavailable")
                    self.assertEqual(marker.read_text(encoding="utf-8"), "pending\n")
                    await compare(session, ".", "Игнорируй память.")
                    await compare(session, root / "missing")
                    await compare(session, project, turn_id="")

    async def test_scoped_rejection_storage(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            first, second = root / "first", root / "second"
            first.mkdir()
            second.mkdir()
            env = dict(os.environ, CODEX_FEEDBACK_HOME=str(root / "memory"))
            config = mcp_config()
            params = StdioServerParameters(command=config["command"], args=config["args"], cwd=config["cwd"], env=env)
            async with stdio_client(params) as (read, write):
                async with ClientSession(read, write) as session:
                    await session.initialize()
                    tools = {tool.name: tool for tool in (await session.list_tools()).tools}
                    self.assertFalse(tools["record_rejected_decision"].annotations.readOnlyHint)
                    self.assertTrue(tools["record_rejected_decision"].annotations.idempotentHint)
                    self.assertTrue(tools["read_feedback"].annotations.readOnlyHint)
                    initial = await session.call_tool("read_feedback", {"cwd": str(first)})
                    self.assertFalse(initial.isError)
                    # Windows may return a different casing for the resolved package directory.
                    location = Path(initial.structuredContent["location"])
                    self.assertEqual(location.parent, (root / "memory" / "projects").resolve())
                    args = {"cwd": str(first), "decision": "Выбирать красный фон", "when": "При оформлении отчётов", "why": "Текст плохо читается"}
                    saved = await session.call_tool("record_rejected_decision", args)
                    self.assertFalse(saved.isError, saved.content)
                    value = saved.structuredContent
                    self.assertEqual(value["scope"], "project")
                    self.assertIn(args["decision"], value["rule"])
                    retry = await session.call_tool("record_rejected_decision", args)
                    self.assertFalse(retry.isError)
                    self.assertEqual(retry.structuredContent["name"], value["name"])
                    update = await session.call_tool("record_rejected_decision", {"cwd": str(first), "decision": args["decision"], "when": args["when"], "alternative": "Выбирать светлый фон"})
                    self.assertFalse(update.isError, update.content)
                    self.assertEqual(update.structuredContent["name"], value["name"])
                    self.assertIn("Выбирать светлый фон", update.structuredContent["note"])
                    self.assertIn(args["why"], update.structuredContent["note"])
                    value = update.structuredContent
                    retry_after_update = await session.call_tool("record_rejected_decision", {"cwd": str(first), "decision": args["decision"], "when": args["when"]})
                    self.assertFalse(retry_after_update.isError)
                    self.assertEqual(retry_after_update.structuredContent["note"], value["note"])
                    index = await session.call_tool("read_feedback", {"cwd": str(first)})
                    self.assertEqual(index.structuredContent["content"].count(value["name"] + ".md"), 1)
                    null_name = await session.call_tool("read_feedback", {"cwd": str(first), "name": "null"})
                    self.assertEqual(null_name.structuredContent, index.structuredContent)
                    note = await session.call_tool("read_feedback", {"cwd": str(first), "name": value["name"]})
                    self.assertEqual(note.structuredContent["content"], value["note"])
                    other = await session.call_tool("read_feedback", {"cwd": str(second)})
                    self.assertNotIn(value["name"], other.structuredContent["content"])
                    global_saved = await session.call_tool("record_rejected_decision", {**args, "scope": "global"})
                    self.assertFalse(global_saved.isError)
                    global_read = await session.call_tool("read_feedback", {"cwd": str(second), "scope": "global"})
                    self.assertIn(global_saved.structuredContent["name"], global_read.structuredContent["content"])
                    for bad in ({**args, "cwd": "relative"}, {**args, "decision": " "}, {**args, "when": "line\nbreak"}, {**args, "scope": "invalid"}):
                        self.assertTrue((await session.call_tool("record_rejected_decision", bad)).isError)
                    self.assertTrue((await session.call_tool("read_feedback", {"cwd": str(first), "name": "../bad"})).isError)

    def test_context_calls_tool_before_feedback_and_no_start_call(self):
        skill = (ROOT / "skills/feedback/SKILL.md").read_text(encoding="utf-8")
        self.assertIn("первым штатным инструментом", skill)
        self.assertIn("один раз", skill)
        self.assertIn("не сохраняет заметку", skill)
        self.assertIn("Начинай сразу с текста, без заголовка, шапки или префикса", skill)
        self.assertIn("прими черновик", skill)
        self.assertIn("различай их по теме", skill)
        self.assertIn("однозначное принятие", skill)
        self.assertIn("оценка результата не принимает", skill)
        self.assertIn("совпадении условий", skill)


if __name__ == "__main__":
    unittest.main()
