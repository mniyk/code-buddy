import dataclasses
from pathlib import Path

import textual
import tree_sitter_typescript
from rich.style import Style
from rich.text import Text
from textual import on, work
from textual._text_area_theme import TextAreaTheme
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.geometry import Offset
from textual.widgets import (
    DirectoryTree,
    Footer,
    Input,
    Label,
    Markdown,
    Rule,
    Static,
    TextArea,
)
from textual.widgets._text_area import LanguageDoesNotExist
from tree_sitter import Language

from code_buddy import notes, qa
from code_buddy.explain import explain
from code_buddy.functions import Target, function_at

SKIP_DIRS = {"node_modules", "target", "venv", "__pycache__", "dist", "build"}

TEXT_AREA_LANGUAGES = {
    ".py": "python",
    ".js": "javascript",
    ".mjs": "javascript",
    ".cjs": "javascript",
    ".jsx": "javascript",
    ".ts": "typescript",
    ".tsx": "tsx",
    ".rs": "rust",
    ".md": "markdown",
    ".json": "json",
    ".toml": "toml",
    ".yaml": "yaml",
    ".yml": "yaml",
    ".css": "css",
    ".html": "html",
    ".sh": "bash",
}


def typescript_query() -> str:
    """Textual has no TypeScript highlighting, so combine its JavaScript query with TypeScript's."""
    javascript = Path(textual.__file__).parent / "tree-sitter" / "highlights" / "javascript.scm"
    typescript = Path(tree_sitter_typescript.__file__).parent / "queries" / "highlights.scm"
    return javascript.read_text(encoding="utf-8") + "\n" + typescript.read_text(encoding="utf-8")


def black_theme() -> TextAreaTheme:
    base = TextAreaTheme.get_builtin_theme("monokai")
    return dataclasses.replace(
        base,
        name="code-buddy",
        base_style=Style(color="#f8f8f2", bgcolor="#000000"),
        gutter_style=Style(color="#888888", bgcolor="#000000"),
        cursor_line_style=Style(bgcolor="#1a1a1a"),
        cursor_line_gutter_style=Style(color="#ffffff", bgcolor="#1a1a1a"),
        selection_style=Style(bgcolor="#4a1f25"),
    )


class ImeInput(Input):
    """Input that shows the real terminal cursor so IME popups appear at the caret."""

    def validate__cursor_visible(self, visible: bool) -> bool:
        return False

    @property
    def cursor_screen_offset(self) -> Offset:
        x, y, _, _ = self.content_region
        scroll_x, _ = self.scroll_offset
        return Offset(x + self._position_to_cell(self.cursor_position) - scroll_x, y)

    def on_focus(self) -> None:
        self.app.call_after_refresh(sync_terminal_cursor, self.app)

    def on_blur(self) -> None:
        self.app.call_after_refresh(sync_terminal_cursor, self.app)


def sync_terminal_cursor(app: App) -> None:
    """Show the terminal cursor at the caret only while an ImeInput has focus."""
    focused = app.focused
    show = isinstance(focused, ImeInput)
    if show:
        app.cursor_position = focused.cursor_screen_offset
        focused.refresh()
    if app._driver is not None and not app.is_headless:
        app._driver.write("\x1b[?25h" if show else "\x1b[?25l")
        app._driver.flush()


class QuestionInput(ImeInput, inherit_bindings=False):
    BINDINGS = [
        Binding("delete", "delete_right", "Delete character right", show=False)
        if b.action == "delete_right"
        else b
        for b in Input.BINDINGS
    ]


def explain_entry(target: Target) -> Static:
    return Static(Text.assemble(("explain> ", "bold #722f37"), target.label), classes="entry")


def question_entry(question: str, label: str) -> Static:
    return Static(
        Text.assemble(("you> ", "bold #722f37"), question, (f"  {label}", "#888888")),
        classes="entry",
    )


def answer_entry(answer: str) -> list[Static | Markdown]:
    return [
        Static(Text("claude>", style="bold #3f7a5a")),
        Markdown(answer, classes="answer", open_links=False),
    ]


def note_entries(note: dict) -> list:
    if note["kind"] == "explain":
        head = Static(
            Text.assemble(("explain> ", "bold #722f37"), note["target"]), classes="entry"
        )
    else:
        head = question_entry(note["question"], note["target"])
    return [head, *answer_entry(note["answer"])]


class CodeTree(DirectoryTree):
    ICON_NODE = "▶ "
    ICON_NODE_EXPANDED = "▼ "
    ICON_FILE = "  "

    def filter_paths(self, paths):
        return [p for p in paths if not p.name.startswith(".") and p.name not in SKIP_DIRS]


class SourceArea(TextArea):
    BINDINGS = [Binding("enter", "explain", "Explain")]

    def action_explain(self) -> None:
        self.app.explain_target()


class CodeBuddyApp(App):
    TITLE = "code-buddy"
    CSS_PATH = "app.tcss"

    BINDINGS = [
        Binding("ctrl+q", "quit", "Quit", priority=True),
    ]

    def __init__(self) -> None:
        super().__init__()
        self.cwd = Path.cwd()
        self.current_file: str | None = None
        self.notes: dict[str, list[dict]] = {}
        self.explaining: set[Target] = set()

    def compose(self) -> ComposeResult:
        with Horizontal(id="body"):
            with Vertical(id="left"):
                yield Label("Tree", id="tree-title")
                yield CodeTree(self.cwd, id="tree")
            with Vertical(id="right"):
                yield Label("Source", id="source-title")
                yield SourceArea(
                    id="source", read_only=True, show_line_numbers=True, soft_wrap=False
                )
                yield Label("Explanation", id="history-title")
                yield VerticalScroll(id="history")
                yield QuestionInput(placeholder="Question>", id="question")
        yield Footer()

    def on_mount(self) -> None:
        source = self.query_one("#source", SourceArea)
        query = typescript_query()
        source.register_language(
            "typescript", Language(tree_sitter_typescript.language_typescript()), query
        )
        source.register_language("tsx", Language(tree_sitter_typescript.language_tsx()), query)
        source.register_theme(black_theme())
        source.theme = "code-buddy"
        self.notes = notes.load_notes(self.cwd)
        self.query_one("#tree", CodeTree).focus()

    @on(DirectoryTree.FileSelected, "#tree")
    def open_file(self, event: DirectoryTree.FileSelected) -> None:
        path = event.path
        try:
            data = path.read_bytes()
        except OSError as e:
            self.notify(f"Cannot open {path.name}: {e}", severity="error")
            return
        source = self.query_one("#source", SourceArea)
        if b"\x00" in data:
            source.load_text("(binary file)")
            source.language = None
        else:
            source.load_text(data.decode("utf-8", errors="replace"))
            try:
                source.language = TEXT_AREA_LANGUAGES.get(path.suffix)
            except LanguageDoesNotExist:
                source.language = None
        self.current_file = path.relative_to(self.cwd).as_posix()
        self.query_one("#source-title", Label).update(f"Source  {self.current_file}")
        self.show_notes()
        source.focus()

    def target(self) -> Target | None:
        """Return the selected lines, or the function at the cursor, or None."""
        if self.current_file is None:
            return None
        source = self.query_one("#source", SourceArea)
        start, end = sorted([source.selection.start, source.selection.end])
        if start != end:
            last = end[0] if end[1] > 0 or end[0] == start[0] else end[0] - 1
            return Target(self.current_file, start[0] + 1, last + 1)
        return function_at(self.cwd, self.current_file, source.cursor_location[0] + 1)

    def show_notes(self) -> None:
        panel = self.query_one("#history", VerticalScroll)
        panel.remove_children()
        for i, note in enumerate(self.notes.get(self.current_file, [])):
            if i:
                panel.mount(Rule(classes="separator"))
            panel.mount(*note_entries(note))
        panel.scroll_end(animate=False)

    def add_entry(self, file: str, *widgets) -> None:
        if file != self.current_file:
            return
        panel = self.query_one("#history", VerticalScroll)
        panel.mount(*widgets)
        panel.scroll_end(animate=False)

    def add_note(self, file: str, note: dict) -> None:
        self.notes.setdefault(file, []).append(note)
        notes.save_notes(self.cwd, self.notes)
        if file == self.current_file:
            self.show_notes()

    def explain_target(self) -> None:
        target = self.target()
        if target is None:
            self.notify("Select lines or place the cursor in a function", severity="warning")
            return
        if target in self.explaining:
            return
        self.explaining.add(target)
        self.explain_lines(target)

    @work
    async def explain_lines(self, target: Target) -> None:
        self.start_entry(target.file, explain_entry(target))
        self.notify(f"Explaining {target.label}...")
        try:
            text = await explain(self.cwd, target)
        except Exception as e:
            self.add_entry(target.file, Static(f"error> {e}", classes="error"))
            self.notify(f"Failed to explain {target.label}", severity="error")
            return
        finally:
            self.explaining.discard(target)
        self.add_note(target.file, {"kind": "explain", "target": target.label, "answer": text})
        self.notify(f"Explained {target.label}")

    def start_entry(self, file: str, head: Static) -> None:
        if file == self.current_file and self.query_one("#history", VerticalScroll).children:
            self.add_entry(file, Rule(classes="separator"))
        self.add_entry(file, head)

    @on(Input.Submitted, "#question")
    def submit_question(self, event: Input.Submitted) -> None:
        text = event.value.strip()
        if not text:
            return
        target = self.target()
        if target is None:
            self.notify("Select lines or place the cursor in a function", severity="warning")
            return
        event.input.value = ""
        event.input.disabled = True
        self.answer(target, text)

    @work
    async def answer(self, target: Target, question: str) -> None:
        self.start_entry(target.file, question_entry(question, target.label))
        self.notify(f"Answering about {target.label}...")
        history = self.notes.get(target.file, [])
        try:
            text = await qa.ask(self.cwd, target, history, question)
        except Exception as e:
            self.add_entry(target.file, Static(f"error> {e}", classes="error"))
            self.notify(f"Failed to answer about {target.label}", severity="error")
        else:
            self.add_note(
                target.file,
                {"kind": "question", "target": target.label, "question": question, "answer": text},
            )
            self.notify(f"Answered about {target.label}")
        finally:
            question_input = self.query_one("#question", Input)
            question_input.disabled = False
            question_input.focus()

