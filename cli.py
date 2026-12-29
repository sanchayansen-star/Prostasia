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


def _kavach(args) -> int:
    """Kavach status, ledger verification with pinned keys, checkpoints, trust resets, the Shield policy."""
    import json

    from backend.store import get_store
    from kavach import attest, shield
    from kavach.trust import Trust

    if args.action == "probe":
        from evals import kavach_probe

        report = kavach_probe.run()
        print(report.text())
        return 0 if report.passed else 2
    s = get_store()
    if args.action == "status":
        print(json.dumps({"trust": Trust(s).table(), "gateway_key": attest.signer().kid,
                          "ledger": attest.verify(s),
                          "recent": s.find("events", type="KAVACH")[-10:]}, indent=2, default=str))
        return 0
    if args.action == "verify":
        result = attest.verify(s)
        print(json.dumps(result, indent=2))
        return 0 if result["ok"] else 2
    if args.action == "checkpoint":
        print(attest.checkpoint(s))
        return 0
    if args.action == "trust-reset":
        if not (args.agent and args.by and args.reason):
            print("trust-reset needs --agent, --by and --reason")
            return 1
        Trust(s).reset(args.agent, by=args.by, reason=args.reason)
        print(Trust(s).table().get(args.agent))
        return 0
    p = shield.load()
    print(f"Shield {p.version}: {len(p.workflows)} behavioural models, {len(p.rules)} rules")
    for r in p.rules:
        print(f"  {r.rule_id:40} {r.verdict:10} {r.severity}")
    return 0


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
    kav = sub.add_parser("kavach")
    kav.add_argument("action", choices=["status", "verify", "checkpoint", "trust-reset", "policy", "probe"])
    kav.add_argument("--agent")
    kav.add_argument("--by", default="")
    kav.add_argument("--reason", default="")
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
    if args.cmd == "kavach":
        return _kavach(args)
    if args.cmd == "kill":
        from backend.store import get_store
        from control import killswitch

        print(killswitch.set_level(get_store(), args.level, by=args.by, reason=args.reason))
        return 0
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
