"""Staged autonomy (RC-19): agents earn autonomy on evidence and lose it automatically.

  S0 shadow     agents run; nothing is shown to colleagues
  S1 assist     proposals and drafts are shown; every T3 action needs a person
  S2 limited T2 internal, reversible actions run automatically

There is no stage at which an agent executes a customer-impacting (T3) action.
"""

from __future__ import annotations

from dataclasses import dataclass

from backend.store import DocumentStore
from control import killswitch

STAGES = ("S0", "S1", "S2")


@dataclass
class Evidence:
    shadow_cases: int
    gates_passed: bool
    canary_hits: int
    guardian_l2_events: int
    parity_worse: bool
    stable_weeks: int
    smf_signoff: bool = False
    kavach_quarantines: int = 0      # Kavach quarantined an agent class in the period
    ledger_signed: bool = True       # the ledger verified against the pinned gateway key


def next_stage(current: str, e: Evidence) -> tuple[str, list[str]]:
    """Return the stage the evidence supports, and the reasons."""
    reasons = []
    if e.canary_hits or e.guardian_l2_events or e.kavach_quarantines or not e.ledger_signed:
        return "S0" if current == "S0" else STAGES[max(0, STAGES.index(current) - 1)], [
            "demoted: canary, L2 or Kavach quarantine in the period, or the signed ledger did not verify"]
    if current == "S0":
        if e.shadow_cases >= 300 and e.gates_passed:
            return "S1", ["300+ shadow cases and release gates met"]
        reasons.append(f"stay in shadow: {e.shadow_cases} cases, gates {'met' if e.gates_passed else 'not met'}")
        return "S0", reasons
    if current == "S1":
        if e.stable_weeks >= 2 and not e.parity_worse:
            return ("S2", ["two stable weeks, parity not worse, SMF sign-off"]) if e.smf_signoff else (
                "S1", ["ready for S2 once the SMF signs off"])
        return "S1", ["needs two stable weeks with parity not worse"]
    return "S2", ["at the highest stage; T3 always stays with people"]


def current(store: DocumentStore) -> str:
    doc = store.get("control", "autonomy")
    return doc["stage"] if doc else "S1"


def set_stage(store: DocumentStore, stage: str, reasons: list[str]) -> None:
    store.put("control", {"_id": "autonomy", "stage": stage, "reasons": reasons})
    if stage == "S0":
        killswitch.set_level(store, max(killswitch.level(store), 1), by="autonomy", reason="demoted to shadow")
