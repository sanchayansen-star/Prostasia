# Retrieval: how Prostasia grounds explanations in the manual

Prostasia uses retrieval-augmented generation (RAG) in one place, on purpose: **A4 explains the rules
engine's decision from the servicing manual**. The rules engine decides; retrieval never does. This
document describes the retrieval stack, what it measured, and the choices behind it. ADR-003 records
the decisions.

## Where RAG is used, and where it is not

| Agent | Retrieval? | Why |
|---|---|---|
| A4 entitlement | **Yes**: searches the manual as of the decision date, writes the explanation from the top passages, may cite only what it retrieved or what the rules engine named | Staff and auditors need the reason in the bank's own words, with checkable citations |
| A2 extraction | No | The documents are the input, read directly by a model with no tools |
| A3 authority | No | Register lookups (OPG, probate, Death Notification Service) are exact queries, not search |
| A5 safeguarding | No | Two fixed graph templates; free-form graph or semantic search would be unbounded |
| A6, A7, A8 | No | Letters use case facts and A4's rationale; needs and outcomes are structured data |

Three rules follow from a regulated setting:

1. **Decisions must replay.** A ranking can change when the manual, the embedder or a setting
   changes. A decision that depends on which passage ranked third cannot be defended later, so
   retrieval only feeds the explanation.
2. **Retrieved text is a way in for prompt injection.** Only the bank's own manual is retrieved.
   Customer documents never enter the context of an agent that can act.
3. **No customer data is embedded.** Embeddings of personal (especially vulnerability) data are
   personal data, hard to erase on request, and can leak the source text.

## The pipeline (`agent/retrieval.py`)

```
query + decision date
   │
   ├─ 1 filter    texts in force on the date (agent/manual.py)        ← point in time
   ├─ 2 rank      BM25 (exact terms)  +  cosine over embeddings (meaning)
   ├─ 3 fuse      Reciprocal Rank Fusion (ranks only; k = 60)
   ├─ 4 rerank    cross-encoder over the top 10 (optional)
   ├─ 5 abstain   best score below the calibrated threshold → no passages
   └─ top 3 passages, each with section, version and SHA-256 → A4's prompt and the evidence packet
```

Settings: `context/retrieval.yaml` (versioned; changing it is a model change).

### Embeddings (`agent/embeddings.py`)

| `PROSTASIA_EMBEDDINGS` | Model | Use |
|---|---|---|
| `hashed` (default) | hashed unigrams and bigrams, 512 dimensions | tests, CI and labs: free, offline, deterministic. Lexical, not semantic |
| `local` | `BAAI/bge-small-en-v1.5`, 384 dimensions, ONNX on CPU via fastembed | the measured production configuration |
| `bedrock` | Amazon Titan Text Embeddings V2, 512 dimensions, normalised | AWS deployment (needs calibration before use) |

Queries and passages are embedded by separate methods: asymmetric models such as BGE expect a query
prefix that passages must not have. Each embedder's name includes model and dimension, and every
cache and index is keyed by it, so a model change forces a re-index instead of comparing vectors
from different spaces.

Install the local models with `uv sync --extra embeddings`.

### Reranking (`agent/rerank.py`)

`PROSTASIA_RERANKER=local` adds a cross-encoder (`Xenova/ms-marco-MiniLM-L-12-v2`). A bi-encoder
compares two independently embedded points; a cross-encoder reads query and passage together. It is
too slow for a whole corpus, so it reorders the 10 fused candidates. On the dev split it raised MRR
from 0.74 to 0.88.

### Vector indexes (`agent/vector_index.py`)

- **In memory** (default): exact cosine search; passage vectors cached under `.prostasia/embeddings/`
  per embedder and manual fingerprint, so a real model embeds the manual once per manual version.
- **Amazon DocumentDB** (`PROSTASIA_VECTOR_INDEX=documentdb`, DocumentDB 5.0+): HNSW index
  (`m` 16, `efConstruction` 64, cosine), queried with `$search` / `vectorSearch`. DocumentDB vector
  indexes cannot be partial or compound, so the "in force on this date" filter is a `$match` after
  the nearest-neighbour step. A post-filter can starve results, so the query over-fetches 4×k.
  Build with `uv run -m cli retrieval --build-index`.

## Point-in-time manual (`agent/manual.py`, `context/manual_history.yaml`)

Every published manual version has an effective date; every superseded section text is archived
with the dates it was in force. Retrieval filters to the texts in force on the decision date
**before** ranking, so a superseded text can never be returned for a date it did not apply.

| Version | From | Changes |
|---|---|---|
| manual@0.8 | 2026-01-01 | First edition (joint accounts held until the survivor visits a branch; UK ID only; paper LPAs in branch) |
| manual@0.9 | 2026-04-01 | Joint accounts no longer frozen |
| manual@1.0 | 2026-10-01 | Tell us once (new BP-1.1); alternative identity routes; OPG View an LPA; reading-age target |

The evidence packet records the query, the decision date, the manual version, the retrieval
configuration, and the section, version and SHA-256 of each passage the model saw. `cli replay`
then reports:

- `manual_text_intact`: every recorded text still exists in the archive with the same fingerprint
  (the archive was not edited). Must always be true.
- `retrieval_reproduced`: searching again as of the recorded date returns the same texts. It may
  legitimately differ after a change of embedder or settings; both configurations are shown.

Amounts live only in `servicing_rules.yaml`, never in the manual text (a test enforces it), so the
two cannot drift apart. The rules engine records its own version with every decision.

## Measuring it (`evals/retrieval_eval.py`, `data/evals/retrieval_set.json`)

84 labelled questions written from what each section means: paraphrases (everyday wording),
exact-term queries, out-of-scope questions (the right answer is nothing), and point-in-time
questions asked as of a past date. Split into **dev** (52, for calibration and model choice) and
**held_out** (32, for the gate), balanced by kind.

Metrics: recall@1, recall@3, MRR, nDCG@3, abstention recall, false abstention, version accuracy
and superseded leaks. Gates (fixed in `context/retrieval.yaml` before measuring): recall@3 ≥ 0.90,
MRR ≥ 0.75, abstention recall ≥ 0.80, false abstention ≤ 0.05, version accuracy 1.0, no leaks.

### Results on the held-out split (30 December 2026)

| Configuration | recall@1 | recall@3 | MRR | nDCG@3 | Abstention | False abstention | Version | Leaks | Gates |
|---|---|---|---|---|---|---|---|---|---|
| hashed stand-in | 0.59 | 0.63 | 0.61 | 0.62 | 0.40 | 0.15 | 1.0 | 0 | not assessed |
| bge-small | 0.63 | 0.81 | 0.72 | 0.74 | 0.80 | 0.04 | 1.0 | 0 | fail (recall, MRR) |
| **bge-small + MiniLM-L12 reranker** | 0.67 | **0.93** | **0.78** | 0.81 | **0.80** | **0.04** | 1.0 | 0 | **pass** |

In the product itself, A4's top passage was the manual section for the rules engine's decision in
41 of 41 queue cases, with both the stand-in and the production configuration: A4's queries are
built from the rules engine's reasons, so they are easy. The labelled set is the hard test.

### What the numbers taught

- **Hashed vectors fail on paraphrases.** "What paperwork proves someone has died?" shares no words
  with "Accept a certified copy of the death certificate". Real embeddings fixed most of these.
- **A reranker earns its place.** It lifted recall@3 from 0.81 to 0.93 on held-out.
- **Abstention is the hard part.** No signal separated relevant from irrelevant questions on dev
  once near-topic negatives were added ("How do I close my own current account?"). Thresholds are
  calibrated by a rule: the highest threshold that keeps false abstention within budget. The
  cross-encoder (trained on web search) scored worse for abstention than plain cosine, so
  abstention uses cosine. The first calibration, on only 5 negatives, abstained on 80% of dev
  negatives but 40% of held-out ones; 20 more dev negatives fixed the estimate.
- **Similarity scores are not probabilities.** BGE cosines bunch between 0.55 and 0.85; a threshold
  is meaningful only for one model, which is why thresholds are keyed by embedder.

### Honest limits

- The set is small (84 questions; 27 in-scope held-out), so one question moves recall@3 by 0.04,
  and both abstention and recall pass with little margin.
- The held-out split was run during development (three configurations, and once before a
  stratification bug in the split was fixed). Before relying on these numbers for a release, write a
  fresh held-out set that nobody has tuned against.
- The Bedrock embedder is tested against a stubbed client, not live; calibrate its abstention
  threshold on Bedrock before use.

## Commands

```bash
uv sync --extra embeddings                                   # local models (one-off download)
uv run -m cli retrieval                                      # held-out metrics and gates
uv run -m cli retrieval --split dev --json
uv run -m cli retrieval --calibrate                          # suggest thresholds from dev
PROSTASIA_EMBEDDINGS=local PROSTASIA_RERANKER=local uv run -m cli gates
PROSTASIA_TEST_MODELS=1 uv run pytest tests/test_retrieval_v2.py   # includes the model test
uv run -m cli retrieval --build-index                        # DocumentDB vector index
```

## Next steps

1. Fine-tune or swap the reranker for one trained on banking or policy text, and re-measure abstention.
2. A larger labelled set, built from real specialist questions in shadow mode, with a fresh held-out split.
3. Generation metrics on top of retrieval: faithfulness of A4's rationale to the passages (an LLM
   judge sampled weekly) alongside the existing citation filter.
4. Point-in-time rules: version `servicing_rules.yaml` by effective date the same way, so a replay
   of an old case uses the rules in force then, not only the manual.
