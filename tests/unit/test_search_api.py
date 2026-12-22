"""Unit tests for the semantic search API."""

from fastapi.testclient import TestClient

from nikshaynavigator.api.deps import get_retriever
from nikshaynavigator.main import create_app
from tests.unit.helpers import make_hit


def test_search_returns_nearest_chunks(client):
    response = client.get("/v1/search", params={"q": "TB diagnosis", "k": 1})

    assert response.status_code == 200
    data = response.json()

    assert data["query"] == "TB diagnosis"
    assert data["count"] == 1
    assert data["results"][0]["document"] == "NTEP Guidelines 2025"
    assert data["results"][0]["page"] == 12
    assert data["results"][0]["headings"] == ["Diagnosis", "Testing"]
    assert data["results"][0]["kind"] == "guideline"
    assert data["results"][0]["score"] == 0.87
    assert "molecular diagnostic test" in data["results"][0]["snippet"]


def test_search_forwards_metadata_filters(client, retriever):
    response = client.get(
        "/v1/search",
        params={"q": "TB diagnosis", "doc_kind": "guideline", "year": "2025"},
    )

    assert response.status_code == 200
    assert response.json()["filters"] == {
        "doc_kind": "guideline",
        "year": "2025",
    }
    assert retriever.last_call["filters"] == {
        "doc_kind": "guideline",
        "year": "2025",
    }


def test_search_rejects_invalid_filter_name(client):
    response = client.get(
        "/v1/search",
        params={"q": "TB diagnosis", "Bad-Name": "value"},
    )

    assert response.status_code == 400
    assert "Invalid filter name" in response.json()["detail"]


def test_search_validates_query(client):
    assert client.get("/v1/search").status_code == 422
    assert client.get("/v1/search", params={"q": ""}).status_code == 422


def test_search_validates_k(client):
    assert client.get("/v1/search", params={"q": "TB", "k": 0}).status_code == 422
    assert client.get("/v1/search", params={"q": "TB", "k": 51}).status_code == 422


def test_search_returns_nearest_result_even_with_low_score(client, retriever):
    retriever.hits = [make_hit(score=0.12)]

    response = client.get("/v1/search", params={"q": "unrelated question"})

    assert response.status_code == 200
    assert response.json()["count"] == 1
    assert response.json()["results"][0]["score"] == 0.12


def test_search_returns_503_without_embedder_but_health_stays_available():
    app = create_app()

    with TestClient(app) as test_client:
        app.dependency_overrides.pop(get_retriever, None)
        app.state.embedder = None

        search_response = test_client.get(
            "/v1/search",
            params={"q": "TB diagnosis"},
        )
        health_response = test_client.get("/health")

    assert search_response.status_code == 503
    assert health_response.status_code == 200
