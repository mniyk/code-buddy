import hashlib
import json
from pathlib import Path

from claude_agent_sdk import ClaudeAgentOptions, ResultMessage, query

from code_buddy import config
from code_buddy.functions import Function

READ_ONLY_TOOLS = ["Read", "Grep", "Glob"]

SYSTEM_PROMPT = (
    "You read the code in the current directory and put its functions "
    "in the order they run. "
    "Only read files; never run or change anything. "
    "Start from the entry point, such as a main function, a script entry "
    "in the package settings, or a framework's startup, and follow the calls. "
    "Include callbacks and event handlers that a framework calls. "
    "List each function once, where it first runs. "
    "Leave out functions that do not run in a normal run, such as tests. "
    "Use only ids from the list you are given."
)

SCHEMA = {
    "type": "object",
    "properties": {
        "order": {
            "type": "array",
            "items": {"type": "integer"},
            "description": "Function ids in the order they run",
        }
    },
    "required": ["order"],
}


class OrderError(Exception):
    pass


def build_prompt(functions: list[Function]) -> str:
    lines = ["Functions in this project, as `id: name (file:start-end)`:", ""]
    lines += [f"{f.id}: {f.name} ({f.file}:{f.start}-{f.end})" for f in functions]
    lines += ["", "Return the ids of these functions in the order they run."]
    return "\n".join(lines)


async def find_call_order(cwd: Path, functions: list[Function]) -> list[int]:
    """Ask Claude to put the functions in run order, and return their ids."""
    options = ClaudeAgentOptions(
        cwd=str(cwd),
        model="haiku",
        system_prompt=SYSTEM_PROMPT,
        tools=READ_ONLY_TOOLS,
        allowed_tools=READ_ONLY_TOOLS,
        permission_mode="dontAsk",
        setting_sources=[],
        output_format={"type": "json_schema", "schema": SCHEMA},
    )
    result = None
    async for message in query(prompt=build_prompt(functions), options=options):
        if isinstance(message, ResultMessage):
            result = message
    if result is None:
        raise OrderError("No result from Claude")
    if result.is_error or not result.structured_output:
        raise OrderError(result.result or result.subtype)
    known = {f.id for f in functions}
    return list(dict.fromkeys(i for i in result.structured_output["order"] if i in known))


def order_path(cwd: Path) -> Path:
    root = cwd.resolve()
    digest = hashlib.sha1(str(root).encode("utf-8")).hexdigest()[:8]
    return config.ORDERS_DIR / f"{root.name}-{digest}.json"


def save_order(cwd: Path, ordered: list[Function]) -> None:
    """Save the order as file and name pairs, so it survives changed line numbers."""
    path = order_path(cwd)
    path.parent.mkdir(parents=True, exist_ok=True)
    data = {"order": [{"file": f.file, "name": f.name} for f in ordered]}
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def load_order(cwd: Path, functions: list[Function]) -> list[int] | None:
    """Return the saved order as ids of the current functions, or None if nothing is saved."""
    path = order_path(cwd)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    ids: dict[tuple[str, str], int] = {}
    for f in functions:
        ids.setdefault((f.file, f.name), f.id)
    order = [ids.get((e.get("file"), e.get("name"))) for e in data.get("order", [])]
    return list(dict.fromkeys(i for i in order if i is not None))

