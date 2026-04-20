from pathlib import Path

import pytest
import structlog


@pytest.fixture
def fixtures_dir() -> Path:
    return Path(__file__).parent / "fixtures"


@pytest.fixture(autouse=True)
def _reset_structlog():
    """Prevent structlog global state from leaking between tests."""
    yield
    structlog.reset_defaults()
