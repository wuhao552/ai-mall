from typing import Annotated

from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient

from commerce_agent.api.dependencies import (
    Actor,
    get_current_actor,
    require_actor,
    require_internal_agent_token,
)
from commerce_agent.api.errors import register_exception_handlers
from commerce_agent.core.config import Settings

CUSTOMER_ID = "00000000-0000-0000-0000-000000000001"
MERCHANT_ID = "00000000-0000-0000-0000-000000000002"


def _probe_app(settings: Settings) -> FastAPI:
    app = FastAPI()
    app.state.settings = settings
    register_exception_handlers(app)

    @app.get("/_demo")
    async def demo(actor: Annotated[Actor, Depends(get_current_actor)]) -> dict[str, str]:
        return {"actorId": str(actor.actor_id), "role": actor.role}

    @app.get("/_customer")
    async def customer(
        actor: Annotated[Actor, Depends(require_actor("customer"))],
    ) -> dict[str, str]:
        return {"actorId": str(actor.actor_id), "role": actor.role}

    @app.get("/_merchant")
    async def merchant(
        actor: Annotated[Actor, Depends(require_actor("merchant"))],
    ) -> dict[str, str]:
        return {"actorId": str(actor.actor_id), "role": actor.role}

    @app.get("/_internal")
    async def internal(
        _: Annotated[None, Depends(require_internal_agent_token)],
    ) -> dict[str, bool]:
        return {"ok": True}

    return app


def test_local_demo_customer_identity(settings: Settings) -> None:
    client = TestClient(_probe_app(settings))

    response = client.get("/_demo", headers={"X-Demo-Customer-Id": CUSTOMER_ID})

    assert response.status_code == 200
    assert response.json() == {"actorId": CUSTOMER_ID, "role": "customer"}


def test_local_demo_merchant_identity(settings: Settings) -> None:
    client = TestClient(_probe_app(settings))

    response = client.get("/_demo", headers={"X-Demo-Merchant-Id": MERCHANT_ID})

    assert response.status_code == 200
    assert response.json() == {"actorId": MERCHANT_ID, "role": "merchant"}


def test_demo_identity_requires_exactly_one_header(settings: Settings) -> None:
    client = TestClient(_probe_app(settings))

    both = client.get(
        "/_demo",
        headers={"X-Demo-Customer-Id": CUSTOMER_ID, "X-Demo-Merchant-Id": MERCHANT_ID},
    )
    missing = client.get("/_demo")

    assert both.status_code == 400
    assert both.json()["code"] == "VALIDATION_FAILED"
    assert missing.status_code == 401
    assert missing.json()["code"] == "UNAUTHENTICATED"
    assert missing.json()["instance"] == "/_demo"
    assert missing.headers["content-type"].startswith("application/problem+json")


def test_demo_identity_rejects_invalid_uuid(settings: Settings) -> None:
    client = TestClient(_probe_app(settings))

    response = client.get("/_demo", headers={"X-Demo-Customer-Id": "not-a-uuid"})

    assert response.status_code == 400
    assert response.json()["code"] == "VALIDATION_FAILED"


def test_non_local_environment_rejects_demo_headers(settings: Settings) -> None:
    production = settings.model_copy(update={"agent_env": "production"})
    client = TestClient(_probe_app(production))

    response = client.get("/_demo", headers={"X-Demo-Customer-Id": CUSTOMER_ID})

    assert response.status_code == 401
    assert response.json()["code"] == "UNAUTHENTICATED"
    assert "开发态" in response.json()["detail"]


def test_actor_role_is_enforced(settings: Settings) -> None:
    client = TestClient(_probe_app(settings))

    wrong_role = client.get("/_merchant", headers={"X-Demo-Customer-Id": CUSTOMER_ID})
    right_role = client.get("/_merchant", headers={"X-Demo-Merchant-Id": MERCHANT_ID})

    assert wrong_role.status_code == 403
    assert wrong_role.json()["code"] == "FORBIDDEN"
    assert right_role.status_code == 200


def test_internal_token_accepts_only_agent_direction_token(settings: Settings) -> None:
    client = TestClient(_probe_app(settings))

    accepted = client.get("/_internal", headers={"X-Internal-Token": "test-agent-token"})
    wrong_token = client.get("/_internal", headers={"X-Internal-Token": "test-backend-token"})
    missing = client.get("/_internal")

    assert accepted.status_code == 200
    assert accepted.json() == {"ok": True}
    assert wrong_token.status_code == 401
    assert wrong_token.json()["code"] == "UNAUTHENTICATED"
    assert missing.status_code == 401


def test_internal_token_works_in_non_local_environment(settings: Settings) -> None:
    production = settings.model_copy(update={"agent_env": "production"})
    client = TestClient(_probe_app(production))

    response = client.get("/_internal", headers={"X-Internal-Token": "test-agent-token"})

    assert response.status_code == 200
