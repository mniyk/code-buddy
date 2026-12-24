import asyncio
from pathlib import Path

from rich.syntax import Syntax
from rich.text import Text
from textual import on, work
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.geometry import Offset
from textual.widgets import (
    Footer,
    Input,
    Label,
    ListItem,
    ListView,
    Markdown,
    Rule,
    Static,
)

from code_buddy import qa

from code_buddy.explain import explain, key, load_explanations, save_explanations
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


def answer_entry(answer: str) -> list[Static | Markdown]:
    return [
        Static(Text("claude>", style="bold #3f7a5a")),
        Markdown(answer, classes="answer", open_links=False),
    ]


class FunctionList(ListView):
    BINDINGS = [Binding("enter", "explain", "Explain")]

    def action_explain(self) -> None:
        self.app.explain_selected()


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
        self.current: Function | None = None
        self.explanations: dict[str, str] = {}
        self.explaining: set[str] = set()
        self.questions: dict[str, list[tuple[str, str]]] = {}

    def compose(self) -> ComposeResult:
        with Horizontal(id="body"):
            with Vertical(id="left"):
                yield Label("Call Order", id="functions-title")
                yield FunctionList(id="functions")
                yield Label("Not in Order", id="rest-title")
                yield FunctionList(id="rest", initial_index=None)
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
        self.explanations = load_explanations(Path.cwd())
        self.questions = qa.load_questions(Path.cwd())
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
        self.current = function
        self.show_explanation(function)
        self.query_one("#source-title", Label).update(
            f"Source  {function.file}:{function.start}-{function.end}"
        )
        self.query_one("#source-code", Static).update(source_view(Path.cwd(), function))
        self.query_one("#source", VerticalScroll).scroll_home(animate=False)

    def show_explanation(self, function: Function) -> None:
        panel = self.query_one("#history", VerticalScroll)
        panel.remove_children()
        text = self.explanations.get(key(function))
        if text is not None:
            panel.mount(*answer_entry(text))
        for i, (question, answer) in enumerate(self.questions.get(key(function), [])):
            if text is not None or i:
                panel.mount(Rule(classes="separator"))
            panel.mount(question_entry(question), *answer_entry(answer))
        panel.scroll_home(animate=False)

    def add_entry(self, function: Function, *widgets) -> None:
        if function != self.current:
            return
        panel = self.query_one("#history", VerticalScroll)
        panel.mount(*widgets)
        panel.scroll_end(animate=False)

    def explain_selected(self) -> None:
        function = self.current
        if function is None:
            return
        k = key(function)
        if k in self.explanations or k in self.explaining:
            return
        self.explaining.add(k)
        self.explain_function(function)

    @work
    async def explain_function(self, function: Function) -> None:
        number = before = after = None
        if function in self.ordered:
            i = self.ordered.index(function)
            number = i + 1
            before = self.ordered[i - 1] if i > 0 else None
            after = self.ordered[i + 1] if i + 1 < len(self.ordered) else None
        self.notify(f"Explaining {function.name}...")
        cwd = Path.cwd()
        try:
            text = await explain(cwd, function, number, before, after)
        except Exception as e:
            self.notify(f"Failed to explain {function.name}: {e}", severity="error")
            return
        finally:
            self.explaining.discard(key(function))
        self.explanations[key(function)] = text
        save_explanations(cwd, self.explanations)
        if self.current == function:
            self.show_explanation(function)
        self.notify(f"Explained {function.name}")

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
    def submit_question(self, event: Input.Submitted) -> None:
        text = event.value.strip()
        if not text:
            return
        function = self.current
        if function is None:
            self.notify("Select a function first", severity="warning")
            return
        event.input.value = ""
        event.input.disabled = True
        self.answer(function, text)

    @work
    async def answer(self, function: Function, question: str) -> None:
        k = key(function)
        if self.query_one("#history", VerticalScroll).children:
            self.add_entry(function, Rule(classes="separator"))
        self.add_entry(function, question_entry(question))
        self.notify(f"Answering about {function.name}...")
        cwd = Path.cwd()
        try:
            text = await qa.ask(
                cwd,
                function,
                self.explanations.get(k),
                self.questions.get(k, []),
                question,
            )
        except Exception as e:
            self.add_entry(function, Static(f"error> {e}", classes="error"))
            self.notify(f"Failed to answer about {function.name}", severity="error")
        else:
            self.questions.setdefault(k, []).append((question, text))
            qa.save_questions(cwd, self.questions)
            if function == self.current:
                self.show_explanation(function)
                self.query_one("#history", VerticalScroll).scroll_end(animate=False)
            self.notify(f"Answered about {function.name}")
        finally:
            question_input = self.query_one("#question", Input)
            question_input.disabled = False
            question_input.focus()

