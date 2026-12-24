import hashlib
from pathlib import Path

BASE_DIR = Path.home() / ".code-buddy"
NOTES_DIR = BASE_DIR / "notes"


def project_file(folder: Path, cwd: Path) -> Path:
    """Return the file in folder for this project, named after its folder and path."""
    root = cwd.resolve()
    digest = hashlib.sha1(str(root).encode("utf-8")).hexdigest()[:8]
    return folder / f"{root.name}-{digest}.json"

