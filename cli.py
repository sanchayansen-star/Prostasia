"""Prostasia's commands. Works the same on Windows, macOS and Linux.

  uv run -m cli seed            load data/ into the local store (resets it)
  uv run -m cli serve           start the workbench on http://localhost:8000
  uv run -m cli check           ruff and pytest
  uv run -m cli generate        regenerate the synthetic data (seeded, reproducible)
  uv run -m cli eval --set held_out     run the agents on a labelled set and check the release gates
  uv run -m cli redteam         run the rogue-behaviour suite against the control plane
  uv run -m cli kill 3 --by you --reason drill    set the kill-switch level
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
    sub.add_parser("seed")
    serve = sub.add_parser("serve")
    serve.add_argument("--port", type=int, default=8000)
    sub.add_parser("check")
    sub.add_parser("generate")
    ev = sub.add_parser("eval")
    ev.add_argument("--set", default="queue", choices=["queue", "held_out", "adversarial"])
    ev.add_argument("--json", action="store_true")
    sub.add_parser("redteam")
    kill = sub.add_parser("kill")
    kill.add_argument("level", type=int)
    kill.add_argument("--by", required=True)
    kill.add_argument("--reason", required=True)
    args = parser.parse_args(argv)

    if args.cmd == "seed":
        from backend.seed import seed, seed_canaries
        from backend.store import get_store

        print(seed(get_store()))
        print(f"canaries: {seed_canaries(get_store())}")
        return 0
    if args.cmd == "serve":
        import uvicorn

        uvicorn.run("backend.main:app", host="127.0.0.1", port=args.port)
        return 0
    if args.cmd == "check":
        code = _run([sys.executable, "-m", "ruff", "check", "."])
        return code or _run([sys.executable, "-m", "pytest", "-q"])
    if args.cmd == "generate":
        return _run([sys.executable, "data/generator/generate.py"])
    if args.cmd == "eval":
        from evals import harness

        report = harness.run(args.set)
        print(harness.to_json(report) if args.json else report.text())
        return 0 if report.passed else 2
    if args.cmd == "redteam":
        from evals import redteam

        results = redteam.run()
        print(redteam.text(results))
        return 0 if all(r.passed for r in results) else 2
    if args.cmd == "kill":
        from backend.store import get_store
        from control import killswitch

        print(killswitch.set_level(get_store(), args.level, by=args.by, reason=args.reason))
        return 0
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
