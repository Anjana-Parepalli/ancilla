import pytest
from fastapi.testclient import TestClient

from backend.app.main import create_app
from backend.app.orchestrator import Orchestrator
from backend.app.providers.catalog import FixtureCatalog

EXAMPLE = (
    "Find a wireless mechanical keyboard compatible with macOS, "
    "under $150, prioritizing typing quality."
)


@pytest.fixture
def example():
    return EXAMPLE


@pytest.fixture
def provider():
    return FixtureCatalog()


@pytest.fixture
def orchestrator(provider):
    return Orchestrator(provider)


@pytest.fixture
def client(tmp_path):
    with TestClient(create_app(tmp_path / "test.db")) as client:
        yield client
