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
class Target:
    """Lines to explain or ask about. name is set when the lines are a function."""

    file: str
    start: int
    end: int
    name: str | None = None

    @property
    def label(self) -> str:
        place = f"{self.file}:{self.start}-{self.end}"
        return f"{place} {self.name}" if self.name else place


def function_at(root: Path, file: str, line: int) -> Target | None:
    """Return the innermost function in file that contains line, or None."""
    path = root / file
    language = LANGUAGES.get(path.suffix)
    if language is None:
        return None
    try:
        tree = Parser(language).parse(path.read_bytes())
    except OSError:
        return None
    found = [f for f in walk(tree.root_node, []) if f[1] <= line <= f[2]]
    if not found:
        return None
    name, start, end = min(found, key=lambda f: f[2] - f[1])
    return Target(file, start, end, name)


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

