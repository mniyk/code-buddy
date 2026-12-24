import json
from pathlib import Path

from claude_agent_sdk import ClaudeAgentOptions, ResultMessage, query

from code_buddy import config
from code_buddy.functions import Function

READ_ONLY_TOOLS = ["Read", "Grep", "Glob"]

SYSTEM_PROMPT = (
    "You help a person read code in the current directory, often written by an AI, "
    "and spot code they did not need. "
    "Only read files; never run or change anything. "
    "Read the README first to learn what the project is for, then the function "
    "and the code around it. "
    "Write in Japanese, in Markdown, with exactly these three sections: "
    "## 何をしているか (two or three sentences), "
    "## なぜここで呼ばれるか (how it connects to the functions before and after it), "
    "## 余計かもしれない部分 (point to lines by number; for each, say concretely "
    "what would break if it were removed, and if nothing would break, call it a "
    "candidate for removal; if there is nothing, say so). "
    "Do not defend code just because it is there."
)


class ExplainError(Exception):
    pass


def describe(function: Function | None) -> str:
    if function is None:
        return "none"
    return f"{function.name} ({function.file}:{function.start}-{function.end})"


def build_prompt(
    function: Function,
    number: int | None,
    before: Function | None,
    after: Function | None,
) -> str:
    lines = [
        f"Explain the function {function.name} in {function.file}, "
        f"lines {function.start}-{function.end}.",
    ]
    if number is None:
        lines.append(
            "It is not in the call order, so it may never run in a normal run."
        )
    else:
        lines += [
            f"It is number {number} in the call order.",
            f"Before it: {describe(before)}",
            f"After it: {describe(after)}",
        ]
    return "\n".join(lines)


async def explain(
    cwd: Path,
    function: Function,
    number: int | None,
    before: Function | None,
    after: Function | None,
) -> str:
    """Ask Claude to explain one function, and return the Markdown."""
    options = ClaudeAgentOptions(
        cwd=str(cwd),
        model="haiku",
        system_prompt=SYSTEM_PROMPT,
        tools=READ_ONLY_TOOLS,
        allowed_tools=READ_ONLY_TOOLS,
        permission_mode="dontAsk",
        setting_sources=[],
    )
    prompt = build_prompt(function, number, before, after)
    result = None
    async for message in query(prompt=prompt, options=options):
        if isinstance(message, ResultMessage):
            result = message
    if result is None:
        raise ExplainError("No result from Claude")
    if result.is_error:
        raise ExplainError(result.result or result.subtype)
    return result.result or ""


def key(function: Function) -> str:
    return f"{function.file}::{function.name}"


def explanations_path(cwd: Path) -> Path:
    return config.project_file(config.EXPLANATIONS_DIR, cwd)


def load_explanations(cwd: Path) -> dict[str, str]:
    try:
        data = json.loads(explanations_path(cwd).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def save_explanations(cwd: Path, explanations: dict[str, str]) -> None:
    path = explanations_path(cwd)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(explanations, ensure_ascii=False, indent=2), encoding="utf-8")

