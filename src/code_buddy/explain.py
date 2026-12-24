from pathlib import Path

from code_buddy import claude
from code_buddy.functions import Target

SYSTEM_PROMPT = (
    "You help a person read code in the current directory, often written by an AI, "
    "and spot code they did not need. "
    "Only read files; never run or change anything. "
    "Read the README first to learn what the project is for, then the lines "
    "you are asked about and the code around them. "
    "Write in Japanese, in Markdown, with exactly these three sections: "
    "## 何をしているか (two or three sentences), "
    "## なぜ必要か (where it is used and what depends on it; search the code to find out), "
    "## 余計かもしれない部分 (point to lines by number; for each, say concretely "
    "what would break if it were removed, and if nothing would break, call it a "
    "candidate for removal; if there is nothing, say so). "
    "Do not defend code just because it is there."
)


def build_prompt(target: Target) -> str:
    if target.name:
        return (
            f"Explain the function {target.name} in {target.file}, "
            f"lines {target.start}-{target.end}."
        )
    return f"Explain lines {target.start}-{target.end} of {target.file}."


async def explain(cwd: Path, target: Target) -> str:
    """Ask Claude to explain the target lines, and return the Markdown."""
    return await claude.run(cwd, SYSTEM_PROMPT, build_prompt(target))

