import os
from dataclasses import dataclass
from pathlib import Path

import tree_sitter_javascript
import tree_sitter_python
import tree_sitter_rust
import tree_sitter_typescript
from tree_sitter import Language, Node, Parser

JAVASCRIPT = Language(tree_sitter_javascript.language())
LANGUAGES = {
    ".py": Language(tree_sitter_python.language()),
    ".js": JAVASCRIPT,
    ".mjs": JAVASCRIPT,
    ".cjs": JAVASCRIPT,
    ".jsx": JAVASCRIPT,
    ".ts": Language(tree_sitter_typescript.language_typescript()),
    ".tsx": Language(tree_sitter_typescript.language_tsx()),
    ".rs": Language(tree_sitter_rust.language()),
}

SKIP_DIRS = {"node_modules", "target", "venv", "__pycache__", "dist", "build"}

FUNCTION_TYPES = {
    "function_definition",
    "function_declaration",
    "generator_function_declaration",
    "method_definition",
    "function_item",
}
CONTAINER_TYPES = {
    "class_definition",
    "class_declaration",
    "abstract_class_declaration",
    "class",
    "trait_item",
}
ARROW_TYPES = {"arrow_function", "function_expression", "function"}
WRAPPER_TYPES = {"decorated_definition", "lexical_declaration", "variable_declaration"}


@dataclass(frozen=True)
class Function:
    id: int
    name: str
    file: str
    start: int
    end: int


def find_functions(root: Path) -> list[Function]:
    """Find the functions in the supported files under root, numbered from 1."""
    found: list[tuple[str, str, int, int]] = []
    for path in source_files(root):
        language = LANGUAGES[path.suffix]
        try:
            tree = Parser(language).parse(path.read_bytes())
        except OSError:
            continue
        file = path.relative_to(root).as_posix()
        for name, start, end in walk(tree.root_node, []):
            found.append((name, file, start, end))
    return [Function(i, *f) for i, f in enumerate(found, start=1)]


def source_files(root: Path) -> list[Path]:
    files = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(
            d for d in dirnames if not d.startswith(".") and d not in SKIP_DIRS
        )
        for name in sorted(filenames):
            path = Path(dirpath) / name
            if path.suffix in LANGUAGES:
                files.append(path)
    return files


def walk(node: Node, scope: list[str]) -> list[tuple[str, int, int]]:
    """Return (qualified name, first line, last line) for each function in node."""
    found = []
    for child in node.named_children:
        name = function_name(child)
        if name is not None:
            outer = node if node.type in WRAPPER_TYPES else child
            start, end = outer.start_point.row + 1, outer.end_point.row + 1
            found.append((".".join(scope + [name]), start, end))
            found += walk(child, scope + [name])
        elif child.type in CONTAINER_TYPES:
            found += walk(child, scope + [field_text(child, "name") or "?"])
        elif child.type == "impl_item":
            found += walk(child, scope + [field_text(child, "type") or "?"])
        else:
            found += walk(child, scope)
    return found


def function_name(node: Node) -> str | None:
    """Return the name if node is a function with a body, otherwise None."""
    if node.type in FUNCTION_TYPES:
        if node.child_by_field_name("body") is None:
            return None
        return field_text(node, "name")
    if node.type == "variable_declarator":
        value = node.child_by_field_name("value")
        if value is not None and value.type in ARROW_TYPES:
            return field_text(node, "name")
    return None


def field_text(node: Node, field: str) -> str | None:
    child = node.child_by_field_name(field)
    return child.text.decode("utf-8", errors="replace") if child is not None else None

