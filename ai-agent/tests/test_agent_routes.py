from __future__ import annotations

from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from commerce_agent.api import dependencies as deps
from commerce_agent.core.config import Settings
from commerce_agent.main import create_app
from commerce_agent.memory.service import MemoryService
from tests.fakes import (
    BASE_TIME,
    CONVERSATION_ID,
    CUSTOMER_ID,
    MERCHANT_ID,
    FakeBackend,
    FakeConversationStore,
    FakeMemoryService,
    FakeMemoryStore,
    FakeProactiveStore,
    StubProactiveEngine,
    StubRuntime,
    make_action,
    make_conversation,
    make_fact,
)

CUSTOMER_HEADERS = {"X-Demo-Customer-Id": str(CUSTOMER_ID)}
MERCHANT_HEADERS = {"X-Demo-Merchant-Id": str(MERCHANT_ID)}


@pytest.fixture
def app(settings: Settings):
    return create_app(settings.model_copy(update={"agent_scheduler_enabled": False}))


def test_customer_can_create_and_list_conversations(app) -> None:
    store = FakeConversationStore()
    app.dependency_overrides[deps.get_conversation_store] = lambda: store

    with TestClient(app) as client:
        created = client.post(
            "/agent/v1/conversations",
            json={"channel": "shopping"},
            headers=CUSTOMER_HEADERS,
        )
        listed = client.get(
            "/agent/v1/conversations",
            params={"channel": "shopping", "limit": 1},
            headers=CUSTOMER_HEADERS,
        )
        missing = client.get("/agent/v1/conversations")

    assert created.status_code == 201
    body = created.json()
    assert body["channel"] == "shopping"
    assert body["title"] is None
    assert body["id"] == str(store.conversation.id)
    assert body["createdAt"].endswith("Z")
    assert listed.status_code == 200
    assert [item["id"] for item in listed.json()["items"]] == [body["id"]]
    assert listed.json()["nextCursor"] is None
    assert missing.status_code == 401


def test_conversation_role_and_ownership_are_enforced(app) -> None:
    store = FakeConversationStore(conversation=make_conversation())
    app.dependency_overrides[deps.get_conversation_store] = lambda: store

    with TestClient(app) as client:
        wrong_customer = client.get(
            f"/agent/v1/conversations/{CONVERSATION_ID}/messages",
            headers={"X-Demo-Customer-Id": str(uuid4())},
        )
        merchant_create = client.post(
            "/agent/v1/conversations",
            json={"channel": "shopping"},
            headers=MERCHANT_HEADERS,
        )

    assert wrong_customer.status_code == 404
    assert wrong_customer.json()["code"] == "NOT_FOUND"
    assert merchant_create.status_code == 403
    assert merchant_create.json()["code"] == "FORBIDDEN"


def test_post_message_streams_and_deduplicates_client_message(app) -> None:
    store = FakeConversationStore(conversation=make_conversation())
    runtime = StubRuntime("customer")
    memory = FakeMemoryService()
    app.dependency_overrides[deps.get_conversation_store] = lambda: store
    app.dependency_overrides[deps.get_agent_runtime] = lambda: runtime
    app.dependency_overrides[deps.get_memory_service] = lambda: memory
    payload = {"content": "  帮我找咖啡机  ", "clientMessageId": str(uuid4())}

    with TestClient(app) as client:
        response = client.post(
            f"/agent/v1/conversations/{CONVERSATION_ID}/messages",
            json=payload,
            headers=CUSTOMER_HEADERS,
        )
        duplicate = client.post(
            f"/agent/v1/conversations/{CONVERSATION_ID}/messages",
            json=payload,
            headers=CUSTOMER_HEADERS,
        )
        history = client.get(
            f"/agent/v1/conversations/{CONVERSATION_ID}/messages",
            headers=CUSTOMER_HEADERS,
        )

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    assert response.headers.get("cache-control") == "no-cache"
    assert response.headers.get("x-accel-buffering") == "no"
    assert "event: text_delta" in response.text
    assert "event: turn_complete" in response.text

    assert len(store.messages) == 1
    user_message = store.messages[0]
    assert user_message.role == "user"
    assert user_message.parts == [{"type": "text", "text": "帮我找咖啡机"}]
    assert store.commits == 1
    assert len(runtime.calls) == 1
    call = runtime.calls[0]
    assert call["actor"].actor_id == CUSTOMER_ID
    assert call["conversation"].id == CONVERSATION_ID
    assert call["user_message"].id == user_message.id
    assert call["store"] is store
    assert call["memory_service"] is memory

    assert duplicate.status_code == 409
    assert duplicate.json()["code"] == "DUPLICATE_CLIENT_MESSAGE"
    assert len(store.messages) == 1
    assert len(runtime.calls) == 1

    assert history.status_code == 200
    items = history.json()["items"]
    assert [message["role"] for message in items] == ["user"]
    assert items[0]["parts"] == [{"type": "text", "text": "帮我找咖啡机"}]
    assert items[0]["createdAt"].endswith("Z")


def test_memory_routes_list_and_delete_only_owned_facts(app) -> None:
    own = make_fact()
    other = make_fact(subject_type="MERCHANT", subject_id=MERCHANT_ID)
    store = FakeMemoryStore([own, other])
    service = MemoryService(store=store, backend=FakeBackend(), clock=lambda: BASE_TIME)
    app.dependency_overrides[deps.get_memory_service] = lambda: service

    with TestClient(app) as client:
        listed = client.get("/agent/v1/memories", headers=CUSTOMER_HEADERS)
        other_delete = client.delete(f"/agent/v1/memories/{other.id}", headers=CUSTOMER_HEADERS)
        deleted = client.delete(f"/agent/v1/memories/{own.id}", headers=CUSTOMER_HEADERS)
        again = client.delete(f"/agent/v1/memories/{own.id}", headers=CUSTOMER_HEADERS)
        after = client.get("/agent/v1/memories", headers=CUSTOMER_HEADERS)

    assert listed.status_code == 200
    items = listed.json()["items"]
    assert [item["id"] for item in items] == [str(own.id)]
    assert items[0]["factKey"] == "budget_max_minor"
    assert items[0]["value"] == {"amountMinor": 200000, "currency": "CNY"}
    assert items[0]["confidence"] == 0.9
    assert items[0]["sourceSummary"] == "来自你的对话"
    assert items[0]["createdAt"].endswith("Z")

    assert other_delete.status_code == 404
    assert other_delete.json()["code"] == "NOT_FOUND"
    assert other.status == "ACTIVE"
    assert deleted.status_code == 204
    assert deleted.text == ""
    assert own.status == "DELETED"
    assert store.commits >= 1
    assert again.status_code == 204
    assert after.json()["items"] == []


def test_proactive_routes_are_subject_scoped_and_ack_dismiss_idempotent(app) -> None:
    own = make_action(status="DELIVERED", delivered_at=BASE_TIME)
    other = make_action(subject_id=uuid4(), delivered_at=BASE_TIME)
    store = FakeProactiveStore([own, other])
    app.dependency_overrides[deps.get_proactive_store] = lambda: store

    with TestClient(app) as client:
        listed = client.get("/agent/v1/proactive-actions", headers=CUSTOMER_HEADERS)
        ack = client.post(f"/agent/v1/proactive-actions/{own.id}/ack", headers=CUSTOMER_HEADERS)
        ack_again = client.post(
            f"/agent/v1/proactive-actions/{own.id}/ack", headers=CUSTOMER_HEADERS
        )
        dismiss = client.post(
            f"/agent/v1/proactive-actions/{own.id}/dismiss", headers=CUSTOMER_HEADERS
        )
        other_customer = client.post(
            f"/agent/v1/proactive-actions/{own.id}/ack",
            headers={"X-Demo-Customer-Id": str(uuid4())},
        )

    assert listed.status_code == 200
    items = listed.json()["items"]
    assert [item["id"] for item in items] == [str(own.id)]
    assert set(items[0]) == {
        "id",
        "triggerType",
        "title",
        "body",
        "payload",
        "deepLink",
        "expiresAt",
    }

    assert ack.status_code == 200
    assert ack.json()["status"] == "ACKED"
    assert ack_again.status_code == 200
    assert ack_again.json()["status"] == "ACKED"
    assert dismiss.status_code == 200
    assert dismiss.json()["status"] == "DISMISSED"
    assert own.status == "DISMISSED"
    assert other_customer.status_code == 404
    assert str(other.id) not in listed.text


def test_internal_event_endpoint_requires_token_and_maps_transient_failure(
    app, settings: Settings
) -> None:
    engine = StubProactiveEngine()
    app.dependency_overrides[deps.get_proactive_engine] = lambda: engine
    envelope = {
        "eventId": str(uuid4()),
        "type": "behavior.event.recorded",
        "schemaVersion": 1,
        "occurredAt": BASE_TIME.isoformat(),
        "subject": {"customerId": str(CUSTOMER_ID)},
        "data": {},
        "traceId": "trace-test",
    }
    headers = {"X-Internal-Token": settings.internal_agent_token.get_secret_value()}

    with TestClient(app) as client:
        no_token = client.post("/internal/v1/events", json=envelope)
        accepted = client.post("/internal/v1/events", json=envelope, headers=headers)
        engine.fail = True
        failed = client.post("/internal/v1/events", json=envelope, headers=headers)

    assert no_token.status_code == 401
    assert accepted.status_code == 202
    assert accepted.json() == {"accepted": True, "eventId": envelope["eventId"]}
    assert len(engine.events) == 1
    assert engine.commits == 1
    assert failed.status_code == 503
    assert failed.headers["content-type"].startswith("application/problem+json")
    assert failed.json()["code"] == "SERVICE_UNAVAILABLE"
    assert engine.rollbacks == 1
    assert engine.commits == 1


def test_merchant_conversation_ownership_is_enforced(app) -> None:
    store = FakeConversationStore(conversation=make_conversation(channel="merchant"))
    app.dependency_overrides[deps.get_conversation_store] = lambda: store

    with TestClient(app) as client:
        wrong = client.get(
            f"/agent/v1/conversations/{CONVERSATION_ID}/messages",
            headers={"X-Demo-Merchant-Id": str(uuid4())},
        )
        owner = client.get(
            f"/agent/v1/conversations/{CONVERSATION_ID}/messages",
            headers=MERCHANT_HEADERS,
        )

    assert wrong.status_code == 404
    assert owner.status_code == 200
