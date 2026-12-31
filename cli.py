"""Prostasia's commands. Works the same on Windows, macOS and Linux.

  uv run -m cli seed            load data/ into the local store (resets it)
  uv run -m cli serve           start the workbench on http://localhost:8000
  uv run -m cli check           ruff and pytest
  uv run -m cli generate        regenerate the synthetic data (seeded, reproducible)
  uv run -m cli eval --set held_out     run the agents on a labelled set and check the release gates
  uv run -m cli redteam         run the rogue-behaviour suite against the control plane
  uv run -m cli retrieval       retrieval quality on the labelled set (--split, --calibrate, --build-index)
  uv run -m cli actions verify  check every action contract and signed receipt (also: paused, resume)
  uv run -m cli proposals CASE  list a case's proposals in review order, with status and receipt
  uv run -m cli approve PRP-..  approve a proposal as a colleague, signing with their key (--as, --second)
  uv run -m cli kill 3 --by you --reason drill    set the kill-switch level
  uv run -m cli outcomes        parity of outcomes for customers with a recorded need
  uv run -m cli replay PRP-x    replay one decision from its evidence packet
  uv run -m cli export-ledger   export the ledger to write-once storage
  uv run -m cli gates           run every eval set and the red team, and write docs/reports/RELEASE_GATES.md
"""

from __future__ import annotations

import argparse
import subprocess
import sys


def _run(cmd: list[str]) -> int:
    print("$", " ".join(cmd))
    return subprocess.call(cmd)  # noqa: S603


def _actions(args) -> int:
    """Action contracts: verify contracts and receipts, list paused action types, resume one."""
    import json

    from backend.store import get_store
    from control import contracts

    store = get_store()
    if args.op == "verify":
        out = contracts.verify_all(store)
        print(json.dumps(out, indent=2))
        return 0 if out["ok"] else 2
    if args.op == "paused":
        print(json.dumps(contracts.paused(store), indent=2))
        return 0
    if not (args.action and args.by and args.reason):
        print("resume needs --action, --by and --reason")
        return 2
    print("resumed" if contracts.resume(store, args.action, args.by, args.reason) else "was not paused")
    return 0


def _proposals(args) -> int:
    """A case's proposals in the order a specialist reviews them."""
    from backend import main

    props = sorted(main.store().find("proposals", case_id=args.case_id), key=main._review_order)
    if not props:
        print(f"no proposals for {args.case_id}")
        return 1
    for p in props:
        amount = p["params"].get("amount_pence")
        money = f" £{amount / 100:,.2f}" if amount else ""
        print(f"{p['proposal_id']}  {p['tier']}  {p['action']}{money}  {p['status']}"
              + (f"  receipt {p['receipt_id']}" if p.get("receipt_id") else ""))
    return 0


def _approve(args) -> int:
    """Approve a proposal from the command line: signs with the colleague's key, then executes."""
    import json

    from backend import main

    try:
        out = main.approve(args.proposal_id, main.Approval(colleague_id=args.colleague,
                                                           second_colleague_id=args.second))
    except main.HTTPException as e:
        print(json.dumps({"status": e.status_code, "detail": e.detail}, indent=2, default=str))
        return 2
    print(json.dumps(out, indent=2, default=str))
    return 0


def _retrieval(args) -> int:
    """Retrieval quality, abstention calibration, and building the DocumentDB vector index."""
    import json

    from evals import retrieval_eval

    if args.build_index:
        from agent import embeddings
        from agent.vector_index import DocumentDBIndex
        from backend.store import get_store

        n = DocumentDBIndex(embeddings.get(), get_store().db).build()
        print(f"embedded {n} manual section texts with {embeddings.get().name}")
        return 0
    if args.calibrate:
        print(json.dumps(retrieval_eval.calibrate("dev"), indent=2))
        return 0
    rep = retrieval_eval.run(args.split)
    print(retrieval_eval.to_json(rep) if args.json else rep.text())
    return 0 if rep.passed else 2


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
    act = sub.add_parser("actions")
    act.add_argument("op", choices=["verify", "paused", "resume"])
    act.add_argument("--action", default="")
    act.add_argument("--by", default="")
    act.add_argument("--reason", default="")
    prp = sub.add_parser("proposals")
    prp.add_argument("case_id")
    apv = sub.add_parser("approve")
    apv.add_argument("proposal_id")
    apv.add_argument("--as", dest="colleague", default="COL-01")
    apv.add_argument("--second", default="")
    ret = sub.add_parser("retrieval")
    ret.add_argument("--split", default="held_out", choices=["held_out", "dev", "all"])
    ret.add_argument("--calibrate", action="store_true", help="suggest abstention thresholds from dev")
    ret.add_argument("--build-index", action="store_true", help="embed the manual into DocumentDB")
    ret.add_argument("--json", action="store_true")
    kav = sub.add_parser("kavach")
    kav.add_argument("action", choices=["status", "verify", "checkpoint", "trust-reset", "policy", "probe"])
    kav.add_argument("--agent")
    kav.add_argument("--by", default="")
    kav.add_argument("--reason", default="")
    kill = sub.add_parser("kill")
    kill.add_argument("level", type=int)
    kill.add_argument("--by", required=True)
    kill.add_argument("--reason", required=True)
    sub.add_parser("outcomes")
    rp = sub.add_parser("replay")
    rp.add_argument("proposal_id")
    sub.add_parser("export-ledger")
    sub.add_parser("gates")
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
    handler = {"retrieval": _retrieval, "actions": _actions, "approve": _approve, "proposals": _proposals,
               "kavach": _kavach}.get(args.cmd)
    if handler:
        return handler(args)
    if args.cmd == "kill":
        from backend.store import get_store
        from control import killswitch

        print(killswitch.set_level(get_store(), args.level, by=args.by, reason=args.reason))
        return 0
    return _week3(args)


def _week3(args) -> int:
    if args.cmd == "outcomes":
        from outcomes import analyst, mart

        results = mart.parity(by_driver=True)
        print(mart.table(results)[["cohort", "metric", "ratio", "ci_low", "ci_high", "alert"]].to_string())
        print(analyst.draft(results).model_dump_json(indent=2))
        return 0
    if args.cmd == "replay":
        from backend.store import get_store
        from control import evidence

        print(evidence.replay(get_store(), args.proposal_id))
        return 0
    if args.cmd == "export-ledger":
        from backend.store import get_store
        from control import evidence

        print(evidence.export_worm(get_store()))
        return 0
    if args.cmd == "gates":
        from evals import report

        path, ok = report.write()
        print(f"Wrote {path}: {'all gates passed' if ok else 'GATES FAILED'}")
        return 0 if ok else 2
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
