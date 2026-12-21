# Plan: a portable system of record

Source: `docs/PORTABLE.md` and `docs/ADR-001.md`.

## Phase 1: Adapters
- `backend/stores.py`: `MongoStore` (DocumentDB through PyMongo: TLS with the RDS CA bundle, `MONGODB-AWS` IAM authentication, `retryWrites=false`) and `CouchbaseStore` (one scope, a collection per allow-listed name, SQL++ with bound parameters). `make_store()` chooses by `PROSTASIA_STORE`: `sqlite`, `documentdb`, `couchbase` or `mongomock`.
- [x] No module outside `backend/` imports a driver

## Phase 2: Conformance
- `tests/test_conformance.py` runs the same tests against every available adapter: the CRUD contract (including array membership in `find`) and a whole workflow.
- [x] Passes on SQLite and on the DocumentDB adapter through mongomock; Couchbase runs when `COUCHBASE_CONNSTR` is set

## Phase 3: Change streams
- `MongoStore.watch()` yields changes with resume tokens, for the Neo4j projection and the outcomes mart.
- [x] Documented in `docs/STATUS.md`; exercised in the Week 3 Day 1 lab
