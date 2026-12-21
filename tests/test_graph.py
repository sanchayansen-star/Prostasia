import json
from pathlib import Path

from graph import projection

LABELS = Path(__file__).resolve().parents[1] / "data" / "evals" / "labels.json"


def test_s02_finds_every_misuse_case_and_nothing_else(store):
    g = projection.build(store)
    labels = {x["case_id"]: x for x in json.loads(LABELS.read_text())}
    for case in store.all("cases"):
        if case["journey"] != "J2_POWER_OF_ATTORNEY":
            continue
        hits = projection.s02_new_payee_repeat(g, case["subject_customer_id"])
        assert bool(hits) == labels[case["case_id"]]["safeguarding_flag"], case["case_id"]


def test_cypher_templates_are_parameterised():
    for text in projection.CYPHER.values():
        assert "$" in text
