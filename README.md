# code-buddy
A TUI that reads Python code with you in call order, explains each function with Claude, and flags code you may not need

## Status

Early development. Right now the app does this:

- **Call Order**: finds the functions in the current directory (`.py`, `.js`, `.mjs`, `.cjs`, `.jsx`, `.ts`, `.tsx`, `.rs` files; hidden folders and `node_modules`, `target`, `venv`, `__pycache__`, `dist`, `build` are skipped) and asks Claude (`haiku` model, read-only tools `Read`, `Grep`, `Glob`) to list them in the order they run
- **Not in Order**: the functions Claude left out of the call order
- **Source**: a source view, empty for now
- **Explanation**: a history panel. Questions you type in the `Question>` box show up here as `you> ...`

The call order is saved to `~/.code-buddy/orders/<folder name>-<hash>.json` and loaded on the next start. Press `Ctrl+R` to ask Claude again.

Claude explanations and unused-code detection are not implemented yet.

## Requirements

- Python 3.13 or newer
- [uv](https://docs.astral.sh/uv/)
- Access to Claude through `claude-agent-sdk` (used to find the call order)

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
| `Enter` | Send the question in the `Question>` box |
| `Ctrl+R` | Ask Claude for the call order again, ignoring the saved order |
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
        ├── config.py    # data folder paths (~/.code-buddy)
        ├── functions.py # finds functions with tree-sitter
        └── order.py     # asks Claude for the call order, saves and loads it
```
