"""Point-in-time manual, pluggable embeddings, vector indexes and the retrieval gate."""

import io
import json
from datetime import date, timedelta

import pytest

from agent import embeddings, manual, retrieval
from agent.vector_index import DocumentDBIndex, InMemoryIndex
from control import evidence
from evals import retrieval_eval

# ------------------------------------------------------------------ the versioned manual


def _days(start: str, end: str, step: int = 7):
    d = date.fromisoformat(start)
    while d.isoformat() <= end:
        yield d.isoformat()
        d += timedelta(days=step)


def test_exactly_one_text_of_each_section_is_in_force_on_any_day():
    sections = {p.section for p in manual.corpus()}
    for day in _days("2026-01-01", "2027-03-31", step=3):
        live = manual.in_force(day)
        counts = {s: sum(p.section == s for p in live) for s in sections}
        assert all(c <= 1 for c in counts.values()), day
        assert {s for s, c in counts.items() if c == 0} <= ({"BP-1.1"} if day < "2026-10-01" else set()), day


def test_nothing_is_in_force_before_the_first_edition():
    assert manual.in_force("2025-12-31") == ()
    assert manual.version_on("2025-12-31") is None
    assert manual.version_on("2026-05-01") == "manual@0.9"
    assert manual.current_version() == "manual@1.0"


def test_superseded_texts_are_archived_with_fingerprints():
    old = manual.text_of("BP-2.4@manual@0.8")
    assert old and "including joint accounts" in old.text and old.effective_to == "2026-03-31"
    now = retrieval.section("BP-2.4", as_of="2026-12-15")
    assert now.version == "manual@0.9" and "leave it open for the survivor" in now.text
    assert old.sha256 != now.sha256


def test_thresholds_live_only_in_the_servicing_rules():
    # The manual refers to "the limit in the servicing rules"; amounts in two places drift apart.
    assert "£" not in manual.MANUAL.read_text(encoding="utf-8")
    assert all("£" not in p.text for p in manual.corpus())


def test_point_in_time_search_returns_the_text_in_force_then():
    q = "joint account survivor remove deceased"
    then = retrieval.search(q, as_of="2026-02-15")
    now = retrieval.search(q, as_of="2026-12-15")
    assert then[0].section == now[0].section == "BP-2.4"
    assert then[0].passage.version == "manual@0.8" and now[0].passage.version == "manual@0.9"


def test_no_superseded_text_ever_leaks():
    for day in _days("2026-01-01", "2026-12-31", step=11):
        for h in retrieval.search("executor identity passport attorney LPA letters joint account", k=5, as_of=day):
            assert h.passage.in_force(day)


def test_retrieval_abstains_when_nothing_is_relevant():
    assert retrieval.search("weather forecast tomorrow", as_of="2026-12-15") == []
    assert retrieval.search("weather forecast tomorrow", as_of="2026-12-15", abstain=False)


# ------------------------------------------------------------------ embeddings and indexes


def test_hashed_embedder_is_deterministic_and_unit_length():
    e = embeddings.HashedEmbedder()
    a, b = e.embed_query("power of attorney"), e.embed_passages(["power of attorney"])[0]
    assert a == b and abs(sum(x * x for x in a) - 1.0) < 1e-9 and e.name == "hashed-bigram-512"


class _FakeBedrock:
    def __init__(self):
        self.calls = []

    def invoke_model(self, **kw):
        self.calls.append(kw)
        body = json.loads(kw["body"])
        return {"body": io.BytesIO(json.dumps({"embedding": [0.5] * body["dimensions"]}).encode())}


def test_bedrock_embedder_calls_titan_v2_with_dimensions_and_normalisation():
    fake = _FakeBedrock()
    e = embeddings.BedrockEmbedder(dim=256, client=fake)
    v = e.embed_query("grant of probate")
    sent = json.loads(fake.calls[0]["body"])
    assert fake.calls[0]["modelId"] == "amazon.titan-embed-text-v2:0"
    assert sent == {"inputText": "grant of probate", "dimensions": 256, "normalize": True}
    assert len(v) == 256 and e.name == "bedrock:amazon.titan-embed-text-v2:0:256"


class _CountingEmbedder(embeddings.HashedEmbedder):
    def __init__(self):
        super().__init__(64)
        self.name, self.passage_calls = "test:counting:64", 0

    def embed_passages(self, texts):
        self.passage_calls += 1
        return super().embed_passages(texts)


def test_passage_vectors_are_cached_per_embedder_and_manual(tmp_path, monkeypatch):
    monkeypatch.setattr("agent.vector_index.CACHE_DIR", tmp_path)
    e = _CountingEmbedder()
    InMemoryIndex(e)
    InMemoryIndex(e)
    assert e.passage_calls == 1 and len(list(tmp_path.iterdir())) == 1


class _FakeColl:
    def __init__(self):
        self.docs, self.pipelines = {}, []

    def replace_one(self, flt, doc, upsert):
        self.docs[flt["_id"]] = doc

    def aggregate(self, pipeline):
        self.pipelines.append(pipeline)
        return [{"_id": k, "embedding": d["embedding"]} for k, d in list(self.docs.items())[:3]]


class _FakeDb(dict):
    def __init__(self):
        super().__init__(manual_passages=_FakeColl())
        self.commands = []

    def command(self, cmd):
        self.commands.append(cmd)


def test_documentdb_index_builds_hnsw_and_post_filters_by_date():
    db = _FakeDb()
    idx = DocumentDBIndex(embeddings.HashedEmbedder(), db)
    n = idx.build()
    assert n == len(manual.corpus()) == len(db["manual_passages"].docs)
    opts = db.commands[0]["indexes"][0]["vectorOptions"]
    assert opts == {"type": "hnsw", "dimensions": 512, "similarity": "cosine", "m": 16, "efConstruction": 64}
    p = idx.pipeline([0.0] * 512, k=3, on="2026-02-15")
    assert p[0]["$search"]["vectorSearch"]["k"] == 12  # over-fetch: the date filter runs after the search
    assert p[1]["$match"]["effective_from"] == {"$lte": "2026-02-15"}
    assert p[1]["$match"]["embedder"] == "hashed-bigram-512" and p[2] == {"$limit": 3}
    q = embeddings.HashedEmbedder().embed_query("joint account")
    scored = idx.search(q, 3, "2026-02-15")
    assert [s for s, _ in scored] == sorted((s for s, _ in scored), reverse=True) and len(scored) == 3


# ------------------------------------------------------------------ the tool, the packet and replay


def test_search_policy_goes_through_the_gateway_with_a_decision_date(store, signed):
    from control import tokens
    from control.gateway import Gateway

    gw = Gateway(store)
    cid = store.all("cases")[0]["case_id"]
    tok = tokens.mint("A4", cid, ["read_case", "search_policy"])
    signed(gw, "A4", cid, "read_case", {}, tok)
    out = signed(gw, "A4", cid, "search_policy", {"query": "joint account", "as_of": "2026-02-15"}, tok)
    hit = next(h for h in out if h["section"] == "BP-2.4")
    assert hit["version"] == "manual@0.8" and len(hit["sha256"]) == 64


def test_evidence_packet_records_what_the_model_saw_and_replay_checks_it(store):
    from agent import orchestrator

    orchestrator.run_queue(store, cap=2)
    packet = evidence.packets(store)[0]["payload"]
    rec = packet["inputs"]["retrieval"]
    assert rec["manual_version"] == manual.version_on(rec["as_of"])
    assert rec["configuration"].startswith("retrieval@")
    assert all(len(p["sha256"]) == 64 for p in rec["passages"])
    r = evidence.replay(store, packet["decision_and_action"]["proposal_id"])
    assert r["match"] and r["manual_text_intact"] and r["retrieval_reproduced"]


def test_replay_notices_an_edited_archive(monkeypatch):
    rec = {"query": "joint account survivor", "as_of": "2026-02-15", "manual_version": "manual@0.8",
           "passages": [{"section": "BP-2.4", "version": "manual@0.8", "sha256": "0" * 64}]}
    assert evidence.replay_retrieval(rec)["manual_text_intact"] is False


# ------------------------------------------------------------------ the gate


def test_retrieval_eval_structural_gates_hold_on_any_embedder():
    rep = retrieval_eval.run("held_out")
    assert rep.superseded_leaks == 0 and rep.version_accuracy == 1.0
    assert rep.questions == len(retrieval_eval.load("held_out")) > 20


def test_retrieval_set_splits_are_balanced_and_disjoint():
    rows = retrieval_eval.load("all")
    dev, held = (
        [r for r in rows if r["split"] == s] for s in ("dev", "held_out"))
    assert not {r["id"] for r in dev} & {r["id"] for r in held}
    for kind in ("paraphrase", "exact", "point_in_time"):
        assert abs(sum(r["kind"] == kind for r in dev) - sum(r["kind"] == kind for r in held)) <= 1


@pytest.mark.skipif(embeddings.os.getenv("PROSTASIA_TEST_MODELS") != "1",
                    reason="downloads models; run with PROSTASIA_TEST_MODELS=1")
def test_production_configuration_meets_the_gates(monkeypatch):
    monkeypatch.setenv("PROSTASIA_EMBEDDINGS", "local")
    monkeypatch.setenv("PROSTASIA_RERANKER", "local")
    assert retrieval_eval.run("held_out").passed
