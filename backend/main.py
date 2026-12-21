"""The Prostasia backend. On main this is a skeleton: the workbench arrives with the pilot (Week 1 Day 4)."""

from __future__ import annotations

from fastapi import FastAPI

app = FastAPI(title="Prostasia")


@app.get("/api/health", operation_id="health")
def health() -> dict:
    """Report that the service is up."""
    return {"status": "ok", "service": "prostasia", "data": "synthetic"}
