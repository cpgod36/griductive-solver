from __future__ import annotations

import json
from pathlib import Path

import pytest

from deduction.core import load_puzzle

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture
def sample_path() -> Path:
    return FIXTURES / "sample_3x3.json"


@pytest.fixture
def sample_puzzle(sample_path):
    return load_puzzle(sample_path)


@pytest.fixture
def sample_data(sample_path) -> dict:
    """The sample as decoded JSON, safe for a test to modify."""
    return json.loads(sample_path.read_text(encoding="utf-8"))
