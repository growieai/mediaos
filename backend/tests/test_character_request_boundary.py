"""The larger image boundary is confined to one exact character-import route."""

from types import SimpleNamespace

import pytest
from fastapi import FastAPI, Request
from fastapi.testclient import TestClient

from app import main


@pytest.fixture(scope="session")
def database():
    return "unit"


@pytest.fixture
def boundary(monkeypatch):
    monkeypatch.setattr(main, "get_settings", lambda: SimpleNamespace(max_request_bytes=262144))
    inner = FastAPI()

    @inner.post("/{path:path}")
    async def echo(request: Request):
        return {"size": len(await request.body())}

    with TestClient(main.RequestBoundary(inner)) as client:
        yield client


def test_larger_bound_is_only_for_exact_uuid_character_submission(boundary):
    route = "/v1/studio/influencers/aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa/character-runs"
    response = boundary.post(route, content=b"x" * 300000)
    assert response.status_code == 200
    assert response.json() == {"size": 300000}
    assert boundary.post(route, content=b"x" * (7 * 1024 * 1024 + 1)).status_code == 413


@pytest.mark.parametrize(
    "route",
    [
        "/v1/workflow-runs",
        "/v1/studio/influencers/invalid/character-runs",
        "/v1/studio/influencers/aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa/character-runs/extra",
        "/v1/studio/character-runs/aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa/review",
    ],
)
def test_general_and_malformed_routes_keep_small_bound(boundary, route):
    assert boundary.post(route, content=b"x" * 262145).status_code == 413
