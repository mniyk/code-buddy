import asyncio
from pathlib import Path

from rich.syntax import Syntax
from rich.text import Text
from textual import on, work
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.geometry import Offset
from textual.widgets import Footer, Input, Label, ListItem, ListView, Static

from code_buddy.functions import Function, find_functions
from code_buddy.order import find_call_order, load_order, save_order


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


def question_entry(question: str) -> Static:
    return Static(Text.assemble(("you> ", "bold #722f37"), question), classes="entry")


def function_item(function: Function, number: int | None = None) -> ListItem:
    head = f"{number} {function.name}" if number is not None else function.name
    return ListItem(
        Label(
            Text.assemble(
                f"{head}\n",
                (f"  {function.file}:{function.start}", "#888888"),
            )
        )
    )


LEXERS = {".mjs": "javascript", ".cjs": "javascript"}


def source_view(cwd: Path, function: Function) -> Syntax | Text:
    path = cwd / function.file
    try:
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return Text(f"Cannot read {function.file}", style="bold #722f37")
    code = "\n".join(lines[function.start - 1 : function.end])
    return Syntax(
        code,
        LEXERS.get(path.suffix) or Syntax.guess_lexer(str(path)),
        theme="monokai",
        line_numbers=True,
        start_line=function.start,
        word_wrap=True,
        background_color="#000000",
    )


class CodeBuddyApp(App):
    TITLE = "code-buddy"
    CSS_PATH = "app.tcss"

    BINDINGS = [
        Binding("ctrl+r", "reorder", "Reorder", priority=True),
        Binding("ctrl+q", "quit", "Quit", priority=True),
    ]

    def __init__(self) -> None:
        super().__init__()
        self.ordered: list[Function] = []
        self.rest: list[Function] = []

    def compose(self) -> ComposeResult:
        with Horizontal(id="body"):
            with Vertical(id="left"):
                yield Label("Call Order", id="functions-title")
                yield ListView(id="functions")
                yield Label("Not in Order", id="rest-title")
                yield ListView(id="rest", initial_index=None)
            with Vertical(id="right"):
                yield Label("Source", id="source-title")
                with VerticalScroll(id="source"):
                    yield Static(id="source-code")
                yield Label("Explanation", id="history-title")
                yield VerticalScroll(id="history")
                yield QuestionInput(placeholder="Question>", id="question")
        yield Footer()

    def on_mount(self) -> None:
        self.query_one("#question").focus()
        self.load_call_order()

    def action_reorder(self) -> None:
        self.load_call_order(reorder=True)

    @work(exclusive=True)
    async def load_call_order(self, reorder: bool = False) -> None:
        cwd = Path.cwd()
        functions = await asyncio.to_thread(find_functions, cwd)
        if not functions:
            self.notify("No functions found", severity="warning")
            return
        order = None if reorder else load_order(cwd, functions)
        if order is not None:
            await self.show_functions(functions, order)
            self.notify("Loaded the saved order")
            return
        self.notify(f"Reading {len(functions)} functions...")
        try:
            order = await find_call_order(cwd, functions)
        except Exception as e:
            self.notify(f"Failed to order functions: {e}", severity="error")
            if not reorder:
                await self.show_functions(functions, [])
            return
        await self.show_functions(functions, order)
        save_order(cwd, self.ordered)
        self.notify(f"Ordered {len(self.ordered)} of {len(functions)} functions")

    @on(ListView.Highlighted, "#functions")
    def ordered_highlighted(self, event: ListView.Highlighted) -> None:
        self.show_source(self.ordered, event.list_view.index)

    @on(ListView.Highlighted, "#rest")
    def rest_highlighted(self, event: ListView.Highlighted) -> None:
        self.show_source(self.rest, event.list_view.index)

    def show_source(self, functions: list[Function], index: int | None) -> None:
        if index is None or not 0 <= index < len(functions):
            return
        function = functions[index]
        self.query_one("#source-title", Label).update(
            f"Source  {function.file}:{function.start}-{function.end}"
        )
        self.query_one("#source-code", Static).update(source_view(Path.cwd(), function))
        self.query_one("#source", VerticalScroll).scroll_home(animate=False)

    async def show_functions(self, functions: list[Function], order: list[int]) -> None:
        by_id = {f.id: f for f in functions}
        chosen = set(order)
        self.ordered = [by_id[i] for i in order]
        self.rest = [f for f in functions if f.id not in chosen]
        ordered_view = self.query_one("#functions", ListView)
        rest_view = self.query_one("#rest", ListView)
        await ordered_view.clear()
        await rest_view.clear()
        await ordered_view.extend(
            [function_item(f, i) for i, f in enumerate(self.ordered, start=1)]
        )
        await rest_view.extend([function_item(f) for f in self.rest])
        if self.ordered:
            ordered_view.index = 0
        elif self.rest:
            rest_view.index = 0

    @on(Input.Submitted, "#question")
    def ask(self, event: Input.Submitted) -> None:
        text = event.value.strip()
        if not text:
            return
        event.input.value = ""
        panel = self.query_one("#history", VerticalScroll)
        panel.mount(question_entry(text))
        panel.scroll_end(animate=False)

