from rich.text import Text
from textual import on
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.geometry import Offset
from textual.widgets import Footer, Input, Label, ListView, Static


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


class CodeBuddyApp(App):
    TITLE = "code-buddy"
    CSS_PATH = "app.tcss"

    BINDINGS = [
        Binding("ctrl+q", "quit", "Quit", priority=True),
    ]

    def compose(self) -> ComposeResult:
        with Horizontal(id="body"):
            with Vertical(id="left"):
                yield Label("Call Order", id="functions-title")
                yield ListView(id="functions")
            with Vertical(id="right"):
                yield Label("Source", id="source-title")
                yield VerticalScroll(id="source")
                yield Label("Explanation", id="history-title")
                yield VerticalScroll(id="history")
                yield QuestionInput(placeholder="Question>", id="question")
        yield Footer()

    def on_mount(self) -> None:
        self.query_one("#question").focus()

    @on(Input.Submitted, "#question")
    def ask(self, event: Input.Submitted) -> None:
        text = event.value.strip()
        if not text:
            return
        event.input.value = ""
        panel = self.query_one("#history", VerticalScroll)
        panel.mount(question_entry(text))
        panel.scroll_end(animate=False)

