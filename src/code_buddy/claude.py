from pathlib import Path

from claude_agent_sdk import ClaudeAgentOptions, ResultMessage, query

READ_ONLY_TOOLS = ["Read", "Grep", "Glob"]


class ClaudeError(Exception):
    pass


async def run(cwd: Path, system_prompt: str, prompt: str) -> str:
    """Send one prompt to Claude with read-only tools, and return the Markdown answer."""
    options = ClaudeAgentOptions(
        cwd=str(cwd),
        model="haiku",
        system_prompt=system_prompt,
        tools=READ_ONLY_TOOLS,
        allowed_tools=READ_ONLY_TOOLS,
        permission_mode="dontAsk",
        setting_sources=[],
    )
    result = None
    async for message in query(prompt=prompt, options=options):
        if isinstance(message, ResultMessage):
            result = message
    if result is None:
        raise ClaudeError("No result from Claude")
    if result.is_error:
        raise ClaudeError(result.result or result.subtype)
    return result.result or ""

