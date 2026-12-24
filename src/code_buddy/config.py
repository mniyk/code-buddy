import hashlib
from pathlib import Path

BASE_DIR = Path.home() / ".code-buddy"
ORDERS_DIR = BASE_DIR / "orders"
EXPLANATIONS_DIR = BASE_DIR / "explanations"
QUESTIONS_DIR = BASE_DIR / "questions"


def project_file(folder: Path, cwd: Path) -> Path:
    """Return the file in folder for this project, named after its folder and path."""
    root = cwd.resolve()
    digest = hashlib.sha1(str(root).encode("utf-8")).hexdigest()[:8]
    return folder / f"{root.name}-{digest}.json"

