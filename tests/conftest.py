import os

import pytest

os.environ["PROSTASIA_PROVIDER"] = "stub"  # tests never call a model

from backend.seed import seed  # noqa: E402
from backend.store import SQLiteStore  # noqa: E402


@pytest.fixture
def store():
    s = SQLiteStore(":memory:")
    seed(s)
    return s


@pytest.fixture
def signed():
    """Call the gateway as the agent's runtime would: with a proof signed by the agent's key."""

    def call(gw, agent_id, case_id, tool, args, token):
        proof = gw.kavach.signer(agent_id).prove(case_id, tool, args, token)
        return gw.call(agent_id, case_id, tool, args, token, proof)

    return call
