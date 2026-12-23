from __future__ import annotations

import json
from collections.abc import Callable
from uuid import UUID

import httpx
import pytest

from commerce_agent.clients import (
    BackendActor,
    BackendClient,
    BackendError,
    BackendUnavailable,
)

CUSTOMER_ID = UUID("00000000-0000-0000-0000-000000000001")
MERCHANT_ID = UUID("00000000-0000-0000-0000-000000000002")
PRODUCT_ID = UUID("10000000-0000-4000-8000-000000000001")
VARIANT_ID = UUID("20000000-0000-4000-8000-000000000001")


def _client(
    handler: Callable[[httpx.Request], httpx.Response],
    *,
    allow_demo_headers: bool = True,
    retry_attempts: int = 0,
) -> BackendClient:
    async_client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    return BackendClient(
        base_url="http://backend.test",
        internal_token="internal-token",
        allow_demo_headers=allow_demo_headers,
        retry_attempts=retry_attempts,
        client=async_client,
    )


async def test_customer_context_sends_internal_token_and_customer_header() -> None:
    seen: dict[str, object] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["url"] = str(request.url)
        seen["token"] = request.headers.get("x-internal-token")
        seen["customer"] = request.headers.get("x-demo-customer-id")
        seen["merchant"] = request.headers.get("x-demo-merchant-id")
        return httpx.Response(200, json={"customerId": str(CUSTOMER_ID)})

    backend = _client(handler)
    result = await backend.get_customer_context(BackendActor("customer", CUSTOMER_ID), CUSTOMER_ID)
    await backend.aclose()

    assert result == {"customerId": str(CUSTOMER_ID)}
    assert seen["url"] == (f"http://backend.test/internal/v1/customers/{CUSTOMER_ID}/context")
    assert seen["token"] == "internal-token"
    assert seen["customer"] == str(CUSTOMER_ID)
    assert seen["merchant"] is None


async def test_merchant_reads_use_merchant_header_and_no_customer_header() -> None:
    seen: dict[str, object] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["customer"] = request.headers.get("x-demo-customer-id")
        seen["merchant"] = request.headers.get("x-demo-merchant-id")
        return httpx.Response(200, json={"merchantId": str(MERCHANT_ID)})

    backend = _client(handler)
    await backend.get_merchant_context(BackendActor("merchant", MERCHANT_ID), MERCHANT_ID)
    await backend.aclose()

    assert seen["merchant"] == str(MERCHANT_ID)
    assert seen["customer"] is None


async def test_service_only_interest_query_has_no_actor_header() -> None:
    seen: dict[str, object] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["customer"] = request.headers.get("x-demo-customer-id")
        seen["merchant"] = request.headers.get("x-demo-merchant-id")
        seen["since"] = request.url.params.get("since")
        return httpx.Response(200, json={"items": [], "nextCursor": None})

    backend = _client(handler)
    result = await backend.get_interests(
        variant_id=VARIANT_ID, since_iso="2026-12-01T00:00:00Z", limit=10
    )
    await backend.aclose()

    assert result == {"items": [], "nextCursor": None}
    assert seen["customer"] is None
    assert seen["merchant"] is None
    assert seen["since"] == "2026-12-01T00:00:00Z"


async def test_non_local_client_does_not_send_demo_headers() -> None:
    seen: dict[str, object] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["customer"] = request.headers.get("x-demo-customer-id")
        return httpx.Response(200, json={})

    backend = _client(handler, allow_demo_headers=False)
    await backend.get_customer_context(BackendActor("customer", CUSTOMER_ID), CUSTOMER_ID)
    await backend.aclose()

    assert seen["customer"] is None


async def test_reads_retry_on_5xx_and_writes_do_not() -> None:
    read_calls: list[str] = []

    def read_handler(request: httpx.Request) -> httpx.Response:
        read_calls.append(request.url.path)
        if len(read_calls) == 1:
            return httpx.Response(503, json={"code": "SERVICE_UNAVAILABLE"})
        return httpx.Response(200, json={"id": str(PRODUCT_ID)})

    backend = _client(read_handler, retry_attempts=1)
    result = await backend.get_product(BackendActor("customer", CUSTOMER_ID), PRODUCT_ID)
    assert result == {"id": str(PRODUCT_ID)}
    assert len(read_calls) == 2

    write_calls: list[str] = []

    def write_handler(request: httpx.Request) -> httpx.Response:
        write_calls.append(request.url.path)
        return httpx.Response(503, json={"code": "SERVICE_UNAVAILABLE"})

    write_backend = _client(write_handler, retry_attempts=3)
    with pytest.raises(BackendUnavailable):
        await write_backend.add_cart_item(
            BackendActor("customer", CUSTOMER_ID),
            CUSTOMER_ID,
            variant_id=VARIANT_ID,
            quantity=1,
        )
    await backend.aclose()
    await write_backend.aclose()
    assert len(write_calls) == 1


async def test_backend_problem_details_are_mapped_without_exposing_secrets() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            409,
            json={
                "code": "STALE_TARGET_VERSION",
                "detail": "目标版本已变化",
                "requestId": "req-123",
            },
        )

    backend = _client(handler, retry_attempts=2)
    with pytest.raises(BackendError) as exc_info:
        await backend.get_product(BackendActor("customer", CUSTOMER_ID), PRODUCT_ID)
    await backend.aclose()

    error = exc_info.value
    assert error.status_code == 409
    assert error.code == "STALE_TARGET_VERSION"
    assert error.request_id == "req-123"
    assert not isinstance(error, BackendUnavailable)


async def test_timeout_and_connection_errors_become_unavailable() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("slow upstream", request=request)

    backend = _client(handler, retry_attempts=0)
    with pytest.raises(BackendUnavailable):
        await backend.get_product(BackendActor("customer", CUSTOMER_ID), PRODUCT_ID)
    await backend.aclose()


async def test_create_change_sends_idempotency_key_and_camel_case_body() -> None:
    seen: dict[str, object] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["idempotency"] = request.headers.get("idempotency-key")
        seen["token"] = request.headers.get("x-internal-token")
        seen["body"] = json.loads(request.content)
        return httpx.Response(201, json={"id": "change-1", "status": "PENDING"})

    backend = _client(handler)
    result = await backend.create_change(
        BackendActor("merchant", MERCHANT_ID),
        MERCHANT_ID,
        change_type="INVENTORY_ADJUST",
        target_type="PRODUCT_VARIANT",
        proposed_payload={"availableQty": 20},
        rationale="补货到 20 件",
        target_id=VARIANT_ID,
        base_version=3,
        idempotency_key="key-1",
    )
    await backend.aclose()

    assert result == {"id": "change-1", "status": "PENDING"}
    assert seen["idempotency"] == "key-1"
    assert seen["body"] == {
        "changeType": "INVENTORY_ADJUST",
        "targetType": "PRODUCT_VARIANT",
        "proposedPayload": {"availableQty": 20},
        "rationale": "补货到 20 件",
        "targetId": str(VARIANT_ID),
        "baseVersion": 3,
    }
