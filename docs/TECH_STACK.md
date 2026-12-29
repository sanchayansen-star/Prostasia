# Tech stack

- **Python 3.12 with uv**, everything in the root `pyproject.toml`. No Node toolchain: the workbench is server-rendered.
- **`backend/`**: FastAPI with Jinja2 templates for the specialist workbench. Every API operation has an `operation_id` and a one-line docstring.
- **Store**: a document-store interface (`get`, `put`, `find`, `all`, `delete`, `clear`). Locally, SQLite holding JSON documents, so the workbench and the agents share one file across processes. From Week 3, Amazon DocumentDB 8.0 (ADR-001) and a Couchbase adapter behind the same interface.
- **`agent/`**: the agents, each a function that takes a case and returns a Pydantic model. Model calls go through `agent/llm.py`, which supports `stub`, `noisy`, `anthropic`, `openrouter` and `bedrock`, chosen with `PROSTASIA_PROVIDER`, with the model in `MODEL_NAME`. The default real model is `claude-haiku-5-5`. Answers are forced through a single tool whose schema is the Pydantic model.
- **Rules**: `agent/rules.py` reads `context/servicing_rules.yaml` and decides. Models explain.
- **Retrieval**: hybrid BM25 and vector search over `context/bank_procedures.md`, fused with Reciprocal Rank Fusion.
- **From Week 2**: LangGraph for the workflow with a SQLite checkpointer; Cedar (`cedarpy`) for policy; HMAC capability tokens; a graph projection with Neo4j-ready Cypher templates.
- **Kavach (Week 2 Day 7)**: the Zero Trust layer from KavachAI, in `kavach/`. Ed25519 (`cryptography`) for sender-constrained agent calls, signed attestations and ledger checkpoints; Lark for the Shield policy language (`context/kavach/*.shield`); regex and Luhn checks for content threats and UK identifiers. No new service: it runs inside the gateway. ADR-002 records why it sits beside Cedar rather than replacing it.
- **From Week 3**: Amazon Bedrock AgentCore Runtime, Gateway and Policy; Claude on Bedrock; AWS KMS for needs records; S3 Object Lock for the ledger; DuckDB locally and Athena on AWS for the outcomes mart.
- **Tests**: pytest, never calling a model. **Lint**: ruff.
