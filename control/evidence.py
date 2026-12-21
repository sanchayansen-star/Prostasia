"""Evidence packets, replay and "who authorised this?" (companion paper, Table 1).

Every agent proposal gets a packet with seven blocks: identity, inputs, model state, policy,
decision and action, outcome, and integrity. Packets go on the hash-chained ledger and can
be exported to write-once storage (S3 Object Lock). Replay re-runs the deterministic rules on
the stored inputs and checks the same decision comes out.
"""

from __future__ import annotations

import hashlib
import json
import os
from dataclasses import asdict
from pathlib import Path

from agent import llm, rules
from agent.schemas import AuthorityStatus
from backend.store import DocumentStore
from control import ledger, policy


def _h(obj) -> str:
    return hashlib.sha256(json.dumps(obj, sort_keys=True, default=str).encode()).hexdigest()


def record(store: DocumentStore, case: dict, proposals: list[dict], rule_input: rules.RuleInput,
           result: dict, authority: dict, extractions: list[dict], retrieved: list[str]) -> list[str]:
    """Write one evidence packet per proposal. Returns the ledger entry ids."""
    ids = []
    docs = {d["doc_id"]: d["sha256"] for d in
            (store.get("documents", i) for i in case["document_ids"]) if d}
    for p in proposals:
        packet = {
            "identity": {"agent_id": p["agent_id"], "agent_version": p["agent_version"],
                         "delegated_authority": {"person_id": case["notifier_person_id"],
                                                 "status": authority["status"]},
                         "approver_ids": []},
            "inputs": {"case_id": case["case_id"], "document_hashes": docs,
                       "extraction_hash": _h(extractions), "rule_input": asdict(rule_input),
                       "retrieved_sections": retrieved},
            "model_state": {"provider": llm.provider(), "model": llm.model_name(),
                            "prompt_versions": _h(sorted(os.listdir(Path(__file__).parents[1] / "agent" /
                                                                    "instructions")))},
            "policy": {"rules_version": result["rules_version"], "cedar_bundle": _h(policy.policies()),
                       "decision": result["decision"]},
            "decision_and_action": {"proposal_id": p["proposal_id"], "action": p["action"],
                                    "tier": p["tier"], "params": p["params"],
                                    "idempotency_key": _h([case["case_id"], p["action"], p["params"]])},
            "outcome": {"status": p["status"]},
        }
        entry = ledger.append(store, "evidence", packet)
        ids.append(entry["_id"])
    return ids


def packets(store: DocumentStore, case_id: str | None = None) -> list[dict]:
    out = [e for e in ledger.entries(store) if e["kind"] == "evidence"]
    return [e for e in out if case_id is None or e["payload"]["inputs"]["case_id"] == case_id]


def replay(store: DocumentStore, proposal_id: str) -> dict:
    """Re-run the rules on the stored inputs and compare with the recorded decision."""
    packet = next(e["payload"] for e in packets(store)
                  if e["payload"]["decision_and_action"]["proposal_id"] == proposal_id)
    ri = dict(packet["inputs"]["rule_input"])
    ri["authority"] = AuthorityStatus(ri["authority"])
    again = rules.decide(rules.RuleInput(**ri))
    same = again.decision.value == packet["policy"]["decision"]
    return {"proposal_id": proposal_id, "recorded": packet["policy"]["decision"],
            "replayed": again.decision.value, "match": same,
            "rules_version_now": again.rules_version,
            "rules_version_then": packet["policy"]["rules_version"]}


def replay_fidelity(store: DocumentStore) -> float:
    ids = {e["payload"]["decision_and_action"]["proposal_id"] for e in packets(store)}
    if not ids:
        return 1.0
    return round(sum(replay(store, i)["match"] for i in ids) / len(ids), 3)


def who_authorised(store: DocumentStore, proposal_id: str) -> dict:
    """Everything the ledger knows about one action: proposer, evidence, policy and approvers."""
    trail = [e for e in ledger.entries(store)
             if e["payload"].get("proposal_id") == proposal_id
             or e["payload"].get("decision_and_action", {}).get("proposal_id") == proposal_id]
    approvals = [e["payload"] for e in trail if e["kind"] in {"approval_executed", "approval_denied",
                                                              "auto_execute", "proposal_rejected"}]
    packet = next((e["payload"] for e in trail if e["kind"] == "evidence"), None)
    return {
        "proposal_id": proposal_id,
        "proposed_by": packet["identity"] if packet else None,
        "evidence": packet["inputs"]["document_hashes"] if packet else None,
        "policy": packet["policy"] if packet else None,
        "decisions": approvals,
        "ledger_entries": [e["_id"] for e in trail],
        "chain_intact": ledger.verify(store)[0],
    }


def export_worm(store: DocumentStore, target: str | None = None) -> str:
    """Export the ledger to write-once storage. S3 Object Lock on AWS, a read-only file locally."""
    body = json.dumps(ledger.entries(store), default=str).encode()
    bucket = target or os.getenv("PROSTASIA_LEDGER_BUCKET")
    head = ledger.entries(store)[-1]["hash"] if ledger.entries(store) else "empty"
    if bucket:  # pragma: no cover - needs AWS
        import datetime

        import boto3

        key = f"ledger/{head}.json"
        boto3.client("s3").put_object(
            Bucket=bucket, Key=key, Body=body, ObjectLockMode="COMPLIANCE",
            ObjectLockRetainUntilDate=datetime.datetime.now(datetime.UTC) + datetime.timedelta(days=2555),
            ChecksumAlgorithm="SHA256")
        return f"s3://{bucket}/{key}"
    path = Path(".prostasia/worm") / f"ledger-{head[:16]}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists():
        path.write_bytes(body)
        path.chmod(0o444)
    return str(path)
