# code-buddy
A TUI that reads Python code with you in call order, explains each function with Claude, and flags code you may not need

## Status

Early development. Right now the app only shows the screen layout:

- **Call Order**: a function list, empty for now
- **Source**: a source view
- **Explanation**: a history panel. Questions you type in the `Question>` box show up here as `you> ...`

Code analysis, Claude explanations and unused-code detection are not implemented yet.

## Requirements

- Python 3.13 or newer
- [uv](https://docs.astral.sh/uv/)

Dependencies (installed by uv): `textual`, `claude-agent-sdk`

## Installation

```sh
git clone <repository-url>
cd code-buddy
uv sync
```

## Usage

```sh
uv run code-buddy
```

You can also run `uv run python -m code_buddy`.

| Key | Action |
| --- | --- |
| `Enter` | Send the question in the `Question>` box |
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
        └── app.tcss     # app styles
```
