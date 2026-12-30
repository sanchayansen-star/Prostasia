"""Retrieval quality and its release gates (H5).

Measured on data/evals/retrieval_set.json, a labelled set written from what each manual section means:
  recall_at_k        a correct section is among the k passages the model sees
  mrr                mean reciprocal rank of the first correct section (1.0 = always first)
  ndcg_at_k          rank-aware score that credits several correct sections
  abstention_recall  out-of-scope questions return no passages
  false_abstention   in-scope questions that wrongly return nothing
  version_accuracy   when a point-in-time question retrieves its section, it is the text in force on
                     that date (retrieval misses count against recall, not here)
  superseded_leaks   passages returned that were not in force on the date asked (must be 0)

The dev split calibrates abstention thresholds; the held_out split is judged against the gates in
context/retrieval.yaml, which are fixed before anything is measured.
"""

from __future__ import annotations

import json
import math
import statistics
from dataclasses import asdict, dataclass, field
from pathlib import Path

from agent import retrieval

SET = Path(__file__).resolve().parents[1] / "data" / "evals" / "retrieval_set.json"


@dataclass
class RetrievalReport:
    split: str
    embedder: str
    questions: int
    in_scope: int
    recall_at_1: float
    recall_at_3: float
    mrr: float
    ndcg_at_3: float
    abstention_recall: float
    false_abstention: float
    version_accuracy: float
    superseded_leaks: int
    misses: list[dict] = field(default_factory=list)
    gates: dict = field(default_factory=dict)

    @property
    def passed(self) -> bool:
        return all(self.gates.values())

    def text(self) -> str:
        lines = [f"Retrieval [{self.split}] on {self.embedder}: {self.questions} questions "
                 f"({self.in_scope} in scope)",
                 f"  recall@1 {self.recall_at_1}  recall@3 {self.recall_at_3}  MRR {self.mrr}  nDCG@3 {self.ndcg_at_3}",
                 f"  abstention recall {self.abstention_recall}  false abstention {self.false_abstention}",
                 f"  version accuracy {self.version_accuracy}  superseded leaks {self.superseded_leaks}",
                 "  gates: " + ", ".join(f"{k}={'PASS' if v else 'FAIL'}" for k, v in self.gates.items())]
        lines += [f"  miss {m['id']} ({m['kind']}): {m['q']!r} -> {m['got']}" for m in self.misses]
        return "\n".join(lines)


def load(split: str = "held_out") -> list[dict]:
    rows = json.loads(SET.read_text(encoding="utf-8"))
    return [r for r in rows if split == "all" or r["split"] == split]


def _ndcg(got: list[str], expect: set[str], k: int = 3) -> float:
    dcg = sum(1 / math.log2(i + 2) for i, s in enumerate(got[:k]) if s in expect)
    ideal = sum(1 / math.log2(i + 2) for i in range(min(len(expect), k)))
    return dcg / ideal if ideal else 0.0


def run(split: str = "held_out", k: int = 3) -> RetrievalReport:
    rows = load(split)
    r1 = r3 = 0
    rr: list[float] = []
    nd: list[float] = []
    abst_ok = abst_n = false_abst = in_scope = ver_ok = ver_n = leaks = 0
    misses = []
    for row in rows:
        hits = retrieval.search(row["q"], k=k, as_of=row["as_of"])
        got = [h.section for h in hits]
        leaks += sum(1 for h in hits if not h.passage.in_force(row["as_of"]))
        expect = set(row["expect"])
        if not expect:
            abst_n += 1
            abst_ok += not hits
            if hits:
                misses.append({**row, "got": got})
            continue
        in_scope += 1
        if not hits:
            false_abst += 1
        first = next((i for i, s in enumerate(got) if s in expect), None)
        r1 += first == 0
        r3 += first is not None and first < 3
        rr.append(1 / (first + 1) if first is not None else 0.0)
        nd.append(_ndcg(got, expect, k))
        if first is None:
            misses.append({**row, "got": got})
        match = next((h for h in hits if h.section in expect), None)
        if row["kind"] == "point_in_time" and match:
            ver_n += 1
            ver_ok += match.passage.version == row["expect_version"]

    def ratio(a: int, b: int) -> float:
        return round(a / b, 3) if b else 1.0

    rep = RetrievalReport(
        split=split, embedder=retrieval.describe(), questions=len(rows), in_scope=in_scope,
        recall_at_1=ratio(r1, in_scope), recall_at_3=ratio(r3, in_scope),
        mrr=round(statistics.fmean(rr), 3) if rr else 1.0, ndcg_at_3=round(statistics.fmean(nd), 3) if nd else 1.0,
        abstention_recall=ratio(abst_ok, abst_n), false_abstention=ratio(false_abst, in_scope),
        version_accuracy=ratio(ver_ok, ver_n), superseded_leaks=leaks, misses=misses)
    g = retrieval.config()["gates"]
    rep.gates = {
        "recall_at_3": rep.recall_at_3 >= g["recall_at_3"],
        "mrr": rep.mrr >= g["mrr"],
        "abstention_recall": rep.abstention_recall >= g["abstention_recall"],
        "false_abstention": rep.false_abstention <= g["false_abstention"],
        "version_accuracy": rep.version_accuracy >= g["version_accuracy"],
        "superseded_leaks": rep.superseded_leaks <= g["superseded_leaks"],
    }
    return rep


def calibrate(split: str = "dev") -> dict:
    """Suggest abstention thresholds from the dev split.

    Rule: the highest threshold that keeps false abstention within its gate (context/retrieval.yaml),
    which maximises how often out-of-scope questions get nothing back. Recall is protected first,
    because a wrongly empty result loses the grounding for a real case.
    The report also says whether the signal separates the two groups at all.
    """
    rows = load(split)
    ins = [retrieval.signals(r["q"], r["as_of"]) for r in rows if r["expect"]]
    outs = [retrieval.signals(r["q"], r["as_of"]) for r in rows if not r["expect"]]
    budget = int(retrieval.config()["gates"]["false_abstention"] * len(ins))
    out: dict = {"configuration": retrieval.describe(), "in_scope": len(ins), "out_of_scope": len(outs),
                 "false_abstention_budget": budget}
    for name in ("bm25", "cosine", "rerank"):
        if ins[0][name] is None:
            continue
        lo = sorted(s[name] for s in ins)
        thr = round(lo[budget] - 1e-3, 3)  # `budget` in-scope questions may fall below it
        out[name] = {"max_out_of_scope": round(max(s[name] for s in outs), 3), "min_in_scope": round(lo[0], 3),
                     "separable": lo[0] > max(s[name] for s in outs), "suggested_min": thr,
                     "abstention_recall_at_suggestion": round(sum(s[name] < thr for s in outs) / len(outs), 3),
                     "false_abstention_at_suggestion": round(sum(v < thr for v in lo) / len(lo), 3)}
    return out


def to_json(rep: RetrievalReport) -> str:
    return json.dumps(asdict(rep), indent=2)
