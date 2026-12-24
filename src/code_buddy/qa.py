import json
from pathlib import Path

from claude_agent_sdk import ClaudeAgentOptions, ResultMessage, query

from code_buddy import config
from code_buddy.functions import Function

READ_ONLY_TOOLS = ["Read", "Grep", "Glob"]
HISTORY_LIMIT = 5

SYSTEM_PROMPT = (
    "You answer questions about a function in the code in the current directory, "
    "often written by an AI. "
    "Only read files; never run or change anything. "
    "You may read any file to answer, including other functions. "
    "Point to lines by number. "
    "Do not defend code just because it is there. "
    "Answer in the same language as the question."
)


class AskError(Exception):
    pass


def build_prompt(
    function: Function,
    explanation: str | None,
    history: list[tuple[str, str]],
    question: str,
) -> str:
    lines = [
        f"The question is about {function.name} in {function.file}, "
        f"lines {function.start}-{function.end}.",
    ]
    if explanation:
        lines += ["", "Explanation given earlier:", explanation]
    if history:
        lines += ["", "Previous questions and answers:"]
        for q, a in history[-HISTORY_LIMIT:]:
            lines += [f"Q: {q}", f"A: {a}", ""]
    lines += ["", "Current question:", question]
    return "\n".join(lines)


async def ask(
    cwd: Path,
    function: Function,
    explanation: str | None,
    history: list[tuple[str, str]],
    question: str,
) -> str:
    """Ask Claude a question about one function, and return the Markdown answer."""
    options = ClaudeAgentOptions(
        cwd=str(cwd),
        model="haiku",
        system_prompt=SYSTEM_PROMPT,
        tools=READ_ONLY_TOOLS,
        allowed_tools=READ_ONLY_TOOLS,
        permission_mode="dontAsk",
        setting_sources=[],
    )
    prompt = build_prompt(function, explanation, history, question)
    result = None
    async for message in query(prompt=prompt, options=options):
        if isinstance(message, ResultMessage):
            result = message
    if result is None:
        raise AskError("No result from Claude")
    if result.is_error:
        raise AskError(result.result or result.subtype)
    return result.result or ""


def questions_path(cwd: Path) -> Path:
    return config.project_file(config.QUESTIONS_DIR, cwd)


def load_questions(cwd: Path) -> dict[str, list[tuple[str, str]]]:
    try:
        data = json.loads(questions_path(cwd).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    if not isinstance(data, dict):
        return {}
    return {k: [(q, a) for q, a in v] for k, v in data.items()}


def save_questions(cwd: Path, questions: dict[str, list[tuple[str, str]]]) -> None:
    path = questions_path(cwd)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(questions, ensure_ascii=False, indent=2), encoding="utf-8")

