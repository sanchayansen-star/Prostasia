# A portable system of record

From the Head of Data Platforms, with Architecture.

## Why

ADR-001 (`docs/ADR-001.md`) chose Amazon DocumentDB for v0 and kept Couchbase as the alternative. We want the choice to stay reversible: a configuration change, not a rewrite.

## What we want

1. **One interface, three adapters.** SQLite (local), DocumentDB through PyMongo with IAM authentication and TLS, and Couchbase through its SDK and SQL++, chosen with `PROSTASIA_STORE`.
2. **A conformance suite.** The same tests run against every adapter: the CRUD contract, array membership in `find`, and a full workflow run. DocumentDB runs in tests through mongomock; Couchbase when `COUCHBASE_CONNSTR` is set.
3. **Change streams.** The DocumentDB adapter exposes a change stream for the Neo4j projection and the outcomes mart, with resume tokens.

## What done looks like

- Conformance tests pass on SQLite and the DocumentDB adapter; the Couchbase adapter is ready for a cluster.
- No product code outside the adapters knows which store it is using.

## Planning

Write the plan to `docs/PLAN_PORTABLE.md`. Reference build: `week3day7-end`.
