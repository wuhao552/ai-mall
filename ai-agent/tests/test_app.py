import re
from contextlib import asynccontextmanager
from typing import Annotated

import pytest
from fastapi import Depends
from fastapi.testclient import TestClient

from commerce_agent.api.dependencies import get_database, get_db_session
from commerce_agent.core.config import Settings
from commerce_agent.main import create_app


class _HealthyDatabase:
    async def ping(self) -> None:
        return None


class _BrokenDatabase:
    async def ping(self) -> None:
        raise RuntimeError("database password secret-dsn")


class _FakeSession:
    pass


class _SessionDatabase:
    def __init__(self) -> None:
        self.entered = 0
        self.exited = 0

    @asynccontextmanager
    async def session(self):
        self.entered += 1
        try:
            yield _FakeSession()
        finally:
            self.exited += 1


@pytest.fixture
def app(settings: Settings):
    return create_app(settings)


def test_healthz_does_not_require_database(app) -> None:
    with TestClient(app) as client:
        response = client.get("/healthz")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_readyz_returns_200_when_database_is_available(app) -> None:
    app.dependency_overrides[get_database] = lambda: _HealthyDatabase()

    with TestClient(app) as client:
        response = client.get("/readyz")

    assert response.status_code == 200
    assert response.json() == {"status": "ready"}


def test_readyz_returns_problem_503_when_database_is_unavailable(app) -> None:
    app.dependency_overrides[get_database] = lambda: _BrokenDatabase()

    with TestClient(app) as client:
        response = client.get("/readyz")

    assert response.status_code == 503
    assert response.headers["content-type"].startswith("application/problem+json")
    body = response.json()
    assert body["code"] == "SERVICE_UNAVAILABLE"
    assert body["status"] == 503
    assert body["instance"] == "/readyz"
    assert "secret-dsn" not in response.text
    assert "X-Request-Id" in response.headers


def test_agent_and_internal_routes_require_credentials(app) -> None:
    with TestClient(app) as client:
        agent_response = client.get("/agent/v1/conversations")
        internal_response = client.post("/internal/v1/events", json={})
        unknown_response = client.get("/agent/v1/does-not-exist")

    assert agent_response.status_code == 401
    assert agent_response.json()["code"] == "UNAUTHENTICATED"
    assert internal_response.status_code == 401
    assert internal_response.json()["code"] == "UNAUTHENTICATED"
    assert unknown_response.status_code == 404
    assert unknown_response.json()["code"] == "NOT_FOUND"


def test_method_not_allowed_uses_problem_json(app) -> None:
    with TestClient(app) as client:
        response = client.post("/healthz")

    assert response.status_code == 405
    assert response.json()["code"] == "METHOD_NOT_ALLOWED"


def test_request_id_is_reused_or_generated(app) -> None:
    with TestClient(app) as client:
        reused = client.get("/healthz", headers={"X-Request-Id": "client-request-123"})
        generated = client.get("/healthz")
        invalid = client.get("/healthz", headers={"X-Request-Id": "invalid value!"})

    assert reused.headers["X-Request-Id"] == "client-request-123"
    assert re.fullmatch(r"[0-9a-f]{32}", generated.headers["X-Request-Id"])
    assert invalid.headers["X-Request-Id"] != "invalid value!"
    assert re.fullmatch(r"[0-9a-f]{32}", invalid.headers["X-Request-Id"])


def test_validation_errors_use_problem_json_without_input_echo(app) -> None:
    @app.get("/_probe/validate")
    async def validate(limit: int) -> dict[str, int]:
        return {"limit": limit}

    with TestClient(app) as client:
        response = client.get("/_probe/validate", params={"limit": "secret-input"})

    assert response.status_code == 400
    assert response.headers["content-type"].startswith("application/problem+json")
    body = response.json()
    assert body["code"] == "VALIDATION_FAILED"
    assert body["errors"][0]["field"]
    assert "secret-input" not in response.text


def test_unhandled_errors_return_safe_problem_500(app) -> None:
    @app.get("/_probe/error")
    async def explode() -> dict[str, str]:
        raise RuntimeError("upstream-secret-prompt")

    with TestClient(app) as client:
        response = client.get("/_probe/error", headers={"X-Request-Id": "req-500"})

    assert response.status_code == 500
    assert response.headers["content-type"].startswith("application/problem+json")
    assert response.headers["X-Request-Id"] == "req-500"
    body = response.json()
    assert body["code"] == "INTERNAL_ERROR"
    assert "upstream-secret-prompt" not in response.text


def test_db_session_dependency_yields_and_closes_session(app) -> None:
    database = _SessionDatabase()

    @app.get("/_probe/session")
    async def session_probe(
        session: Annotated[object, Depends(get_db_session)],
    ) -> dict[str, str]:
        return {"type": type(session).__name__}

    with TestClient(app) as client:
        app.state.database = database
        response = client.get("/_probe/session")

    assert response.status_code == 200
    assert response.json() == {"type": "_FakeSession"}
    assert database.entered == 1
    assert database.exited == 1
