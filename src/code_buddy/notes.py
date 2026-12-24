import json
from pathlib import Path

from code_buddy import config


def notes_path(cwd: Path) -> Path:
    return config.project_file(config.NOTES_DIR, cwd)


def load_notes(cwd: Path) -> dict[str, list[dict]]:
    """Return the explanations and questions for each file, in the order they were made."""
    try:
        data = json.loads(notes_path(cwd).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def save_notes(cwd: Path, notes: dict[str, list[dict]]) -> None:
    path = notes_path(cwd)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(notes, ensure_ascii=False, indent=2), encoding="utf-8")

