"""The outcomes mart: Consumer Duty MI and the PRIN 2A.9.10R parity test.

On AWS the mart is pseudonymised Apache Iceberg tables in S3, fed by DocumentDB change
streams and queried with Athena. Locally, DuckDB runs the same SQL over the same rows.
"""

from __future__ import annotations

import json
import random
from dataclasses import dataclass
from pathlib import Path

import duckdb
import pandas as pd

HISTORY = Path(__file__).resolve().parents[1] / "data" / "outcomes" / "history.json"

# metric -> (column, adverse when higher?, description)
METRICS = {
    "contacts": ("contacts", True, "Contacts per case"),
    "repeat_information_events": ("repeat_information_events", True, "Repeat-information events"),
    "documents_rerequested": ("documents_rerequested", True, "Documents asked for twice"),
    "days_to_settle": ("days_to_settle", True, "Days to settle"),
    "days_to_authority": ("days_to_authority", True, "Days to authority recorded"),
    "days_to_essential_funds": ("days_to_essential_funds", True, "Days to essential funds"),
    "complaint_rate": ("complaint", True, "Complaint rate"),
    "attorney_channel_ok": ("attorney_channel_ok", False, "Attorney could use their chosen channel"),
}
ALERT_RATIO = 1.20
TARGET_RATIO = 1.10


def load(path: Path = HISTORY) -> pd.DataFrame:
    return pd.DataFrame(json.loads(path.read_text(encoding="utf-8")))


def sql(query: str, df: pd.DataFrame | None = None) -> pd.DataFrame:
    """Run Athena-style SQL over the mart. The table is called `outcomes`."""
    outcomes = load() if df is None else df  # noqa: F841 - DuckDB reads the local variable
    return duckdb.sql(query).df()


@dataclass
class Parity:
    metric: str
    description: str
    cohort: str
    vulnerable: float
    others: float
    ratio: float
    ci_low: float
    ci_high: float
    alert: bool


def _ratio(v: float, o: float, adverse_high: bool) -> float:
    if adverse_high:
        return v / o if o else float("inf")
    return o / v if v else float("inf")  # for "good" metrics, a lower vulnerable value is adverse


def parity(df: pd.DataFrame | None = None, by_driver: bool = False, n_boot: int = 400,
           seed: int = 7) -> list[Parity]:
    """Ratio of each outcome for customers with a recorded need against everyone else.

    A ratio above 1 means worse for the vulnerable cohort. An alert needs the ratio above
    1.20 and a bootstrap interval that excludes 1.0.
    """
    df = load() if df is None else df
    rng = random.Random(seed)
    cohorts = [("ALL_NEEDS", df["needs_recorded"])]
    if by_driver:
        cohorts += [(d, df["driver"] == d) for d in ["HEALTH", "LIFE_EVENT", "RESILIENCE", "CAPABILITY"]]
    out = []
    others = df[~df["needs_recorded"]]
    for cohort, mask in cohorts:
        vul = df[mask]
        for name, (col, adverse_high, desc) in METRICS.items():
            v, o = vul[col].dropna().astype(float), others[col].dropna().astype(float)
            if len(v) < 10 or len(o) < 10:
                continue
            point = _ratio(v.mean(), o.mean(), adverse_high)
            vs, os_ = v.tolist(), o.tolist()
            boots = sorted(
                _ratio(sum(rng.choices(vs, k=len(vs))) / len(vs), sum(rng.choices(os_, k=len(os_))) / len(os_),
                       adverse_high) for _ in range(n_boot))
            lo, hi = boots[int(0.025 * n_boot)], boots[int(0.975 * n_boot) - 1]
            out.append(Parity(name, desc, cohort, round(v.mean(), 3), round(o.mean(), 3), round(point, 3),
                              round(lo, 3), round(hi, 3), point > ALERT_RATIO and lo > 1.0))
    return out


def table(results: list[Parity]) -> pd.DataFrame:
    return pd.DataFrame([r.__dict__ for r in results])
