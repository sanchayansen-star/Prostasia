"""Document store adapters behind one interface (ADR-001).

  sqlite      local default: one file, shared by the workbench and the agents
  documentdb  Amazon DocumentDB 8.0 (or any MongoDB-API store) through PyMongo; IAM auth on AWS
  couchbase   Couchbase Capella or Server through the Couchbase Python SDK and SQL++

Choose with PROSTASIA_STORE. Every adapter passes the same conformance tests
(tests/test_conformance.py), so moving between them is a configuration change, not a redesign.
"""

from __future__ import annotations

import json
import os
from typing import Any

from backend.store import COLLECTIONS, DocumentStore, SQLiteStore


class MongoStore:
    """Amazon DocumentDB through the MongoDB API. Tests use mongomock with the same code."""

    def __init__(self, client=None, database: str = "prostasia") -> None:
        if client is None:
            client = self._connect()
        self.db = client[database]

    @staticmethod
    def _connect():
        """Connect to DocumentDB with IAM authentication (no database password) and TLS."""
        from pymongo import MongoClient

        uri = os.environ["DOCUMENTDB_URI"]  # mongodb://<cluster-endpoint>:27017/
        return MongoClient(
            uri, tls=True, tlsCAFile=os.getenv("DOCUMENTDB_CA_FILE", "global-bundle.pem"),
            authMechanism="MONGODB-AWS", authSource="$external", retryWrites=False,
            readPreference="secondaryPreferred",
        )

    def _coll(self, collection: str):
        if collection not in COLLECTIONS:
            raise KeyError(f"unknown collection {collection}")
        return self.db[collection]

    def get(self, collection: str, doc_id: str) -> dict | None:
        return self._coll(collection).find_one({"_id": doc_id})

    def put(self, collection: str, doc: dict) -> dict:
        if "_id" not in doc:
            raise ValueError("documents need an _id")
        clean = json.loads(json.dumps(doc, default=str))
        self._coll(collection).replace_one({"_id": doc["_id"]}, clean, upsert=True)
        return doc

    def put_many(self, collection: str, docs: list[dict]) -> None:
        for d in docs:
            self.put(collection, d)

    def insert_new(self, collection: str, doc: dict) -> bool:
        from pymongo.errors import DuplicateKeyError

        try:
            self._coll(collection).insert_one(json.loads(json.dumps(doc, default=str)))
            return True
        except DuplicateKeyError:
            return False

    def find(self, collection: str, **equals: Any) -> list[dict]:
        return list(self._coll(collection).find(equals).sort("_id", 1))

    def all(self, collection: str) -> list[dict]:
        return list(self._coll(collection).find({}).sort("_id", 1))

    def delete(self, collection: str, doc_id: str) -> None:
        self._coll(collection).delete_one({"_id": doc_id})

    def clear(self) -> None:
        for name in COLLECTIONS:
            self.db[name].delete_many({})

    def watch(self, collection: str, resume_after: dict | None = None):
        """DocumentDB change stream, for the Neo4j projection and the outcomes mart.

        Retention is bounded, so callers checkpoint `resume_after` tokens and can rebuild.
        """
        return self._coll(collection).watch(full_document="updateLookup", resume_after=resume_after)


class CouchbaseStore:  # pragma: no cover - needs a Couchbase cluster; see labs/week3day1
    """Couchbase Capella or Server: one scope per environment, one collection per collection."""

    def __init__(self) -> None:
        from datetime import timedelta

        from couchbase.auth import PasswordAuthenticator
        from couchbase.cluster import Cluster
        from couchbase.options import ClusterOptions

        auth = PasswordAuthenticator(os.environ["COUCHBASE_USER"], os.environ["COUCHBASE_PASSWORD"])
        self.cluster = Cluster(os.environ["COUCHBASE_CONNSTR"], ClusterOptions(auth))
        self.cluster.wait_until_ready(timedelta(seconds=10))
        self.bucket = os.getenv("COUCHBASE_BUCKET", "prostasia")
        self.scope = self.cluster.bucket(self.bucket).scope(os.getenv("COUCHBASE_SCOPE", "dev"))

    def _coll(self, collection: str):
        if collection not in COLLECTIONS:
            raise KeyError(f"unknown collection {collection}")
        return self.scope.collection(collection)

    def get(self, collection: str, doc_id: str) -> dict | None:
        from couchbase.exceptions import DocumentNotFoundException

        try:
            return self._coll(collection).get(doc_id).content_as[dict]
        except DocumentNotFoundException:
            return None

    def put(self, collection: str, doc: dict) -> dict:
        self._coll(collection).upsert(doc["_id"], json.loads(json.dumps(doc, default=str)))
        return doc

    def insert_new(self, collection: str, doc: dict) -> bool:
        from couchbase.exceptions import DocumentExistsException

        try:
            self._coll(collection).insert(doc["_id"], json.loads(json.dumps(doc, default=str)))
            return True
        except DocumentExistsException:
            return False

    def put_many(self, collection: str, docs: list[dict]) -> None:
        for d in docs:
            self.put(collection, d)

    def _query(self, collection: str, where: str = "", params: dict | None = None) -> list[dict]:
        self._coll(collection)  # validates the name before it reaches SQL++
        # collection is from the COLLECTIONS allow-list; field names are identifiers; values are parameters
        stmt = f"SELECT RAW c FROM `{collection}` AS c {where} ORDER BY META(c).id"  # noqa: S608
        return list(self.scope.query(stmt, named_parameters=params or {}).rows())

    def find(self, collection: str, **equals: Any) -> list[dict]:
        if not equals:
            return self.all(collection)
        clauses = []
        for i, key in enumerate(equals):
            if not key.isidentifier():
                raise ValueError("field names must be identifiers")
            clauses.append(f"(c.`{key}` = $v{i} OR ARRAY_CONTAINS(c.`{key}`, $v{i}))")
        params = {f"v{i}": v for i, v in enumerate(equals.values())}
        return self._query(collection, "WHERE " + " AND ".join(clauses), params)

    def all(self, collection: str) -> list[dict]:
        return self._query(collection)

    def delete(self, collection: str, doc_id: str) -> None:
        self._coll(collection).remove(doc_id)

    def clear(self) -> None:
        for name in COLLECTIONS:
            self.scope.query(f"DELETE FROM `{name}`").execute()  # noqa: S608 - allow-listed name


def make_store(kind: str | None = None) -> DocumentStore:
    kind = (kind or os.getenv("PROSTASIA_STORE", "sqlite")).lower()
    if kind == "sqlite":
        return SQLiteStore()
    if kind == "documentdb":
        return MongoStore()
    if kind == "couchbase":
        return CouchbaseStore()
    if kind == "mongomock":
        import mongomock

        return MongoStore(client=mongomock.MongoClient())
    raise ValueError(f"unknown store {kind}")
