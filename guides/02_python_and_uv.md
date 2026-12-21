# Python and uv

uv manages Python, the virtual environment and packages from one file, `pyproject.toml`.

| Command | What it does |
|---|---|
| `uv sync` | creates `.venv` and installs exactly what `uv.lock` says |
| `uv sync --extra aws` | adds the Week 3 AWS packages |
| `uv run -m cli check` | runs a module inside the environment, without activating it |
| `uv run pytest -q` | runs the tests |
| `uv add <package>` | adds a dependency (your coding agent does this during builds) |

You never need `pip install` or `source .venv/bin/activate`. `uv run` works the same on Windows, macOS and Linux, which is why every command in the course uses it.

## Modules

`uv run -m agent` runs `agent/__main__.py`. `uv run -m cli seed` runs `cli.py` with the argument `seed`. The project root is on the import path, so `from agent.rules import decide` works from anywhere in the repo.
