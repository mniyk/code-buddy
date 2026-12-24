from pathlib import Path

from code_buddy import claude
from code_buddy.functions import Target

HISTORY_LIMIT = 5

SYSTEM_PROMPT = (
    "You answer questions about code in the current directory, "
    "often written by an AI. "
    "Only read files; never run or change anything. "
    "You may read any file to answer. "
    "Point to lines by number. "
    "Do not defend code just because it is there. "
    "Answer in the same language as the question."
)


def build_prompt(target: Target, history: list[dict], question: str) -> str:
    lines = []
    if history:
        lines.append("Earlier notes on this file:")
        for note in history[-HISTORY_LIMIT:]:
            if note["kind"] == "explain":
                lines += [f"Explanation of {note['target']}:", note["answer"], ""]
            else:
                lines += [
                    f"Q about {note['target']}: {note['question']}",
                    f"A: {note['answer']}",
                    "",
                ]
    lines += [
        f"The question is about {target.label} (lines {target.start}-{target.end}).",
        "Current question:",
        question,
    ]
    return "\n".join(lines)


async def ask(cwd: Path, target: Target, history: list[dict], question: str) -> str:
    """Ask Claude a question about the target lines, and return the Markdown answer."""
    return await claude.run(cwd, SYSTEM_PROMPT, build_prompt(target, history, question))

