"""The `d` fixture test_tools.py uses when run through its own main()."""
import tempfile
from pathlib import Path

import pytest


@pytest.fixture
def d():
    with tempfile.TemporaryDirectory() as tmp:
        yield Path(tmp)
