import pytest
from fastapi.testclient import TestClient

from nikshaynavigator.api.deps import get_retriever, get_session
from nikshaynavigator.main import create_app
from tests.unit.helpers import make_hit


class FakeRetriever:
    def __init__(self):
        self.hits = [make_hit()]
        self.last_call = None

    async def search(self, session, question, *, k=5, filters=None):
        self.last_call = {
            "question": question,
            "k": k,
            "filters": filters or {},
        }
        return self.hits[:k]


async def fake_session():
    yield object()


@pytest.fixture
def retriever():
    return FakeRetriever()


@pytest.fixture
def client(retriever):
    app = create_app()
    app.dependency_overrides[get_retriever] = lambda: retriever
    app.dependency_overrides[get_session] = fake_session

    with TestClient(app) as test_client:
        yield test_client

    app.dependency_overrides.clear()
