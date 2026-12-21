"""Prostasia's commands. Works the same on Windows, macOS and Linux.

  uv run -m cli check           ruff and pytest
  uv run -m cli generate        regenerate the synthetic data (seeded, reproducible)
  uv run -m cli serve           start the backend on http://localhost:8000

The builds add more: seed, eval, redteam, kill, outcomes, replay, export-ledger and gates.
"""

from __future__ import annotations

import argparse
import subprocess
import sys


def _run(cmd: list[str]) -> int:
    print("$", " ".join(cmd))
    return subprocess.call(cmd)  # noqa: S603


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="cli")
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("check")
    sub.add_parser("generate")
    serve = sub.add_parser("serve")
    serve.add_argument("--port", type=int, default=8000)
    args = parser.parse_args(argv)
    if args.cmd == "check":
        code = _run([sys.executable, "-m", "ruff", "check", "."])
        return code or _run([sys.executable, "-m", "pytest", "-q"])
    if args.cmd == "generate":
        return _run([sys.executable, "data/generator/generate.py"])
    if args.cmd == "serve":
        import uvicorn

        uvicorn.run("backend.main:app", host="127.0.0.1", port=args.port)
        return 0
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
