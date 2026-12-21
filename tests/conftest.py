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
