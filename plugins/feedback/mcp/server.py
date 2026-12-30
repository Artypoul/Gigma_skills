"""Local feedback procedures and scoped memory tools."""
import json
import runpy
from functools import cache
from pathlib import Path
from typing import Literal

SKILL = Path(__file__).resolve().parents[1] / "skills" / "feedback" / "SKILL.md"
HELPER = SKILL.parent / "scripts" / "feedback.py"
PROMPT_HOOK = runpy.run_path(str(SKILL.parents[2] / "hooks" / "prompt_submit.py"))
SECTIONS = {
    "correction": ("Correction", "Draft review", "Memory maintenance"),
    "draft_review": ("Draft review", "Memory maintenance"),
    "result_check": ("Result check", "Memory maintenance"),
    "project_rule": ("Project rule",),
}


def section(text: str, heading: str) -> str:
    marker = f"## {heading}\n\n"
    if text.count(marker) != 1:
        raise ValueError(f"Missing or duplicate feedback section: {heading}")
    return text.split(marker, 1)[1].split("\n## ", 1)[0].strip()


def apply_feedback(action: Literal["correction", "draft_review", "result_check", "project_rule"]) -> str:
    """Return the applicable instructions without storing conversation content."""
    text = SKILL.read_text(encoding="utf-8")
    procedure = "\n\n".join(f"## {heading}\n\n{section(text, heading)}" for heading in SECTIONS[action])
    if action == "result_check":
        return ("For an incoming positive assessment, briefly acknowledge it without another question. "
                "It does not accept a draft; praise alone is not a memory rule without a clearly approved concrete practice in context. "
                "If its intended target is unclear, clarify it.\n\n" + procedure)
    return procedure


def validate_cwd(cwd: str) -> None:
    path = Path(cwd)
    if not path.is_absolute() or not path.is_dir():
        raise ValueError("cwd must be an existing absolute directory")


def location(cwd: str, scope: str) -> str:
    validate_cwd(cwd)
    helper = runpy.run_path(str(HELPER))
    return str(helper["directory_for_scope"](cwd, scope).resolve())


def cli(command: str, cwd: str, scope: str, *args: str) -> str:
    helper = runpy.run_path(str(HELPER))
    return helper["run_command"]([command, "--cwd", cwd, "--scope", scope, *args])


@cache
def memory_reader():
    from importlib.util import module_from_spec, spec_from_file_location

    spec = spec_from_file_location("feedback_read_helper", HELPER)
    helper = module_from_spec(spec)
    spec.loader.exec_module(helper)
    project_reads = runpy.run_path(str(Path(__file__).with_name("project_reads.py")))
    # The hook and the read tool share this namespace. Writes load the original helper separately.
    helper.project_dir = project_reads["ProjectReadDirectory"](helper.project_dir, helper.feedback_root)
    return vars(helper)


@cache
def action_reviews():
    module = runpy.run_path(str(SKILL.parents[2] / "hooks" / "action_review.py"))
    return module["ActionReviews"](PROMPT_HOOK, memory_reader)


def check_memory_on_prompt(cwd: str, prompt: str, turn_id: str) -> str:
    """Return the hook response as a single JSON text block."""
    PROMPT_HOOK['validate_event'](cwd, prompt, turn_id)
    state = action_reviews().begin_turn(turn_id, PROMPT_HOOK["opted_out"](prompt))
    result = PROMPT_HOOK["prompt_result"](cwd, prompt, turn_id, helper=memory_reader,
                                          ignore_memory=state == 'off')
    return PROMPT_HOOK["encode"](result)


def check_feedback_action(cwd: str, turn_id: str, tool_name: str, tool_input: dict) -> str:
    """Keep the native denial visible even if local validation fails."""
    try:
        result = action_reviews().before(cwd, turn_id, tool_name, tool_input)
    except Exception:
        result = {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                  "permissionDecisionReason": "Feedback не смог проверить действие. Проверь установку плагина."}}
    return PROMPT_HOOK["encode"](result)


def review_feedback(token: str, assessment: str | None = None, cwd: str | None = None,
                    repository: str | None = None, verdict: str | None = None,
                    proposal: str | None = None, evidence: dict | None = None,
                    decision_refs: dict | None = None) -> str:
    result = action_reviews().page(token, assessment, cwd, repository, verdict,
                                   proposal, evidence, decision_refs)
    return PROMPT_HOOK["encode"](result)


def read_feedback(cwd: str, scope: Literal["project", "global"] = "project", name: str | None = None) -> dict[str, str]:
    """Read an index or note without modifying memory."""
    validate_cwd(cwd)
    helper = memory_reader()
    directory, content = helper["read_in_scope"](cwd, scope, name)
    return {"scope": scope, "location": str(directory.resolve()), "content": content}


def record_rejected_decision(cwd: str, decision: str, when: str, scope: Literal["project", "global"] = "project",
                             why: str | None = None, alternative: str | None = None) -> dict[str, str]:
    """Save and verify a specific rejected decision and its conditions."""
    directory = location(cwd, scope)
    def field(value: str) -> str:
        if not value.strip() or len(value.splitlines()) != 1 or any(c in value for c in '\n\r\v\f\x1c\x1d\x1e\x85\u2028\u2029'):
            raise ValueError("Fields must be nonempty single lines")
        return value.strip()
    decision, when = field(decision), field(when)
    why = field(why) if why is not None else None
    alternative = field(alternative) if alternative is not None else None
    args = [f"--decision={decision}", f"--when={when}"]
    if why is not None:
        args.append(f"--why={why}")
    if alternative is not None:
        args.append(f"--alternative={alternative}")
    result = json.loads(cli("reject", cwd, scope, *args))
    actual_name, rule = result["name"], result["rule"]
    note = cli("read", cwd, scope, "--name", actual_name)
    index = cli("index", cwd, scope)
    body = note.split("\n---\n", 1)[1].splitlines()
    if not body or body[0] != rule or decision not in rule or f"Когда применять: {when}" not in body or (why is not None and f"Почему: {why}" not in body) or (alternative is not None and alternative not in rule):
        raise RuntimeError("Stored note differs from the requested decision; inspect memory before retrying")
    if f"- [{actual_name}]({actual_name}.md) — " not in index:
        raise RuntimeError("Stored note is missing from the index; inspect memory before retrying")
    return {"scope": scope, "location": directory, "name": actual_name, "rule": rule, "note": note}


if __name__ == "__main__":
    stdio = runpy.run_path(str(Path(__file__).with_name("stdio.py")))
    handlers = {tool.__name__: tool for tool in (
        apply_feedback, check_memory_on_prompt, read_feedback, record_rejected_decision,
        check_feedback_action, review_feedback,
    )}
    stdio["run"](handlers)
