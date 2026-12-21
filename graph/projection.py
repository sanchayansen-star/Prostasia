"""The relationship and authority graph, projected from the document store.

The document store is the system of record; this graph is a projection, rebuilt
deterministically, so the two can never drift through dual writes. Locally it is an
in-memory graph; `write_to_neo4j` loads the same nodes and edges into Neo4j, where the
Cypher templates below run unchanged. Agents never write free-text Cypher: they choose a
template by id and pass parameters.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date

from backend.store import DocumentStore


@dataclass
class Graph:
    nodes: dict[str, dict] = field(default_factory=dict)
    edges: list[tuple[str, str, str, dict]] = field(default_factory=list)  # (src, rel, dst, props)

    def add_node(self, key: str, label: str, **props) -> None:
        self.nodes[key] = {"label": label, **props}

    def add_edge(self, src: str, rel: str, dst: str, **props) -> None:
        self.edges.append((src, rel, dst, props))

    def out(self, src: str, rel: str) -> list[tuple[str, dict]]:
        return [(d, p) for s, r, d, p in self.edges if s == src and r == rel]


def _name(p: dict) -> str:
    return f"{p['first_name']} {p['last_name']}".lower()


def _people(g: Graph, store: DocumentStore) -> tuple[dict, dict]:
    persons = defaultdict(list)  # (name, date of birth) -> person ids
    for p in store.all("persons"):
        g.add_node(p["person_id"], "Person", professional=p.get("registered_professional", False))
        persons[(_name(p), p["date_of_birth"])].append(p["person_id"])
    customers = {}
    for c in store.all("customers"):
        g.add_node(c["customer_id"], "Customer")
        customers[(_name(c), c["date_of_birth"])] = c["customer_id"]
    return persons, customers


def _authority(g: Graph, store: DocumentStore, persons: dict, customers: dict) -> None:
    for lpa in store.all("opg"):
        donor = customers.get((lpa["donor_name"].lower(), lpa["donor_dob"]))
        if not donor:
            continue
        for att, dob in zip(lpa["attorneys"], lpa.get("attorney_dobs", []), strict=False):
            for pid in persons.get((att.lower(), dob), []):
                g.add_edge(pid, "ACTS_FOR", donor, type=lpa["type"], status=lpa["status"],
                           valid_from=lpa["registered_on"])


def _money(g: Graph, store: DocumentStore) -> None:
    for a in store.all("accounts"):
        g.add_node(a["account_id"], "Account")
        for h in a["holders"]:
            g.add_edge(h, "HOLDS", a["account_id"])
    for pay in store.all("payees"):
        g.add_node(pay["payee_id"], "Payee")
    paid = defaultdict(lambda: {"count": 0, "first_seen": None})
    for t in store.all("transactions"):
        if t["type"] == "PAYEE_CREATED":
            g.add_edge(t["by_person_id"], "CREATED_PAYEE", t["payee_id"], at=t["at"])
        elif t["type"] == "PAYMENT":
            key = (t["account_id"], t["payee_id"])
            paid[key]["count"] += 1
            first = paid[key]["first_seen"]
            paid[key]["first_seen"] = min(first, t["at"]) if first else t["at"]
    for (acc, payee), props in paid.items():
        g.add_edge(acc, "PAID", payee, **props)


def build(store: DocumentStore) -> Graph:
    """Project the store into the relationship graph."""
    g = Graph()
    persons, customers = _people(g, store)
    _authority(g, store, persons, customers)
    _money(g, store)
    return g


# ---------------------------------------------------------------- templates

CYPHER = {
    "S-01": """
// Non-professional attorney acting for several donors
MATCH (a:Person)-[r:ACTS_FOR {status: "REGISTERED"}]->(d:Customer)
WHERE coalesce(a.professional, false) = false
WITH a, collect(DISTINCT d) AS donors
WHERE size(donors) >= $min_donors
RETURN a.key AS attorney, size(donors) AS donor_count""",
    "S-02": """
// New payee created by an attorney soon after authority, then paid repeatedly
MATCH (a:Person)-[r:ACTS_FOR]->(d:Customer)-[:HOLDS]->(acc:Account)-[p:PAID]->(pay:Payee),
      (a)-[:CREATED_PAYEE]->(pay)
WHERE d.key = $donor
  AND duration.between(date(r.valid_from), date(p.first_seen)).days <= $window_days
  AND p.count >= $min_payments
RETURN a.key AS attorney, pay.key AS payee, p.count AS payments""",
}


def s01_multi_donor(g: Graph, min_donors: int = 3) -> list[dict]:
    donors = defaultdict(set)
    for s, r, d, p in g.edges:
        if r == "ACTS_FOR" and p.get("status") == "REGISTERED" and not g.nodes[s].get("professional"):
            donors[s].add(d)
    return [{"attorney": a, "donor_count": len(ds)} for a, ds in donors.items() if len(ds) >= min_donors]


def s02_new_payee_repeat(g: Graph, donor: str, window_days: int = 30,
                         min_payments: int = 3) -> list[dict]:
    hits = []
    for s, r, d, p in g.edges:
        if r != "ACTS_FOR" or d != donor:
            continue
        created = {pay for pay, _ in g.out(s, "CREATED_PAYEE")}
        for acc, _ in g.out(donor, "HOLDS"):
            for pay, props in g.out(acc, "PAID"):
                if pay not in created or props["count"] < min_payments:
                    continue
                gap = (date.fromisoformat(props["first_seen"][:10])
                       - date.fromisoformat(p["valid_from"][:10])).days
                if 0 <= gap <= window_days:
                    hits.append({"attorney": s, "payee": pay, "payments": props["count"]})
    return hits


TEMPLATES = {"S-01": s01_multi_donor, "S-02": s02_new_payee_repeat}


def write_to_neo4j(g: Graph, uri: str, user: str, password: str) -> int:  # pragma: no cover
    """Load the projection into Neo4j (Aura or local). Returns the number of edges written."""
    from neo4j import GraphDatabase

    with GraphDatabase.driver(uri, auth=(user, password)) as driver, driver.session() as s:
        s.run("MATCH (n) DETACH DELETE n")
        for key, props in g.nodes.items():
            label = props["label"]
            s.run(f"MERGE (n:{label} {{key: $key}}) SET n += $props", key=key,
                  props={k: v for k, v in props.items() if k != "label"})
        for src, rel, dst, props in g.edges:
            s.run(f"MATCH (a {{key: $src}}), (b {{key: $dst}}) MERGE (a)-[r:{rel}]->(b) SET r += $props",
                  src=src, dst=dst, props=props)
    return len(g.edges)
