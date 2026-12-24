# code-buddy
A TUI that reads code with you, explains functions and selected lines with Claude, and flags code you may not need

## Status

Early development. Right now the app does this:

- **Tree**: the files in the current directory (hidden files and folders and `node_modules`, `target`, `venv`, `__pycache__`, `dist`, `build` are skipped). Select a file to open it in Source
- **Source**: the code of the selected file, read-only, with syntax highlighting and line numbers. The title shows `Source  <file>`. Binary files show `(binary file)`
- **Explanation**: a history panel for the open file. Press `Enter` in Source to ask Claude (`haiku` model, read-only tools `Read`, `Grep`, `Glob`) to explain the selected lines, or, if nothing is selected, the function at the cursor (functions are found in `.py`, `.js`, `.mjs`, `.cjs`, `.jsx`, `.ts`, `.tsx`, `.rs` files). The request shows up here as `explain> <file>:<start>-<end> <function>`. The explanation is written in Japanese Markdown with three sections: what it does (`何をしているか`), why it is needed (`なぜ必要か`), and parts that may not be needed (`余計かもしれない部分`). It shows up here as `claude>`. Questions you type in the `Question>` box are about the selected lines or the function at the cursor, and show up here as `you> ...`. Claude (`haiku` model, read-only tools `Read`, `Grep`, `Glob`) answers each one as `claude>`, in the language of your question. Claude also gets the last 5 explanations and questions and answers for that file. If something goes wrong, the panel shows `error> ...`

Explanations and questions and answers are saved to `~/.code-buddy/notes/<folder name>-<hash>.json` and loaded on the next start.

## Requirements

- Python 3.13 or newer
- [uv](https://docs.astral.sh/uv/)
- Access to Claude through `claude-agent-sdk` (used to explain code and to answer questions)

Dependencies (installed by uv): `textual`, `claude-agent-sdk`, `tree-sitter`, `tree-sitter-python`, `tree-sitter-javascript`, `tree-sitter-typescript`, `tree-sitter-rust`

## Installation

```sh
git clone <repository-url>
cd code-buddy
uv sync
```

## Usage

Run it in the folder of the code you want to read:

```sh
uv run code-buddy
```

You can also run `uv run python -m code_buddy`.

| Key | Action |
| --- | --- |
| `Enter` | Send the question in the `Question>` box to Claude about the selected lines or the function at the cursor |
| `Enter` (in Source) | Ask Claude to explain the selected lines or the function at the cursor |
| `Ctrl+Q` | Quit |

## Project Structure

```
.
├── .gitignore
├── .python-version      # Python 3.13
├── LICENSE
├── README.md
├── pyproject.toml
├── uv.lock
└── src/
    └── code_buddy/
        ├── __init__.py
        ├── __main__.py  # entry point (code-buddy command)
        ├── app.py       # Textual app (CodeBuddyApp)
        ├── app.tcss     # app styles
        ├── claude.py    # sends a prompt to Claude with read-only tools
        ├── config.py    # data folder paths (~/.code-buddy)
        ├── explain.py   # asks Claude to explain a function or lines
        ├── functions.py # finds the function at a line with tree-sitter
        ├── notes.py     # saves and loads explanations and questions and answers
        └── qa.py        # asks Claude questions about a function or lines
```
