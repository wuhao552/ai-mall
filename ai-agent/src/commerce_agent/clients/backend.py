"""Spring Boot 内部 API 客户端。

AI 服务只通过 `/internal/v1/**` 读写业务事实；客户端统一附加内部服务令牌、
当前会话绑定的主体头（仅 local 环境）、读取重试和稳定的错误映射。
日志中不记录请求体、响应正文、令牌或联系方式。
"""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass
from typing import Any, Literal, Protocol
from uuid import UUID

import httpx

_LOGGER = logging.getLogger("commerce_agent.backend")


class ActorLike(Protocol):
    role: str
    actor_id: UUID


@dataclass(frozen=True, slots=True)
class BackendActor:
    """在不需要 FastAPI 依赖的组件中构造的主体引用。"""

    role: Literal["customer", "merchant"]
    actor_id: UUID


class BackendError(Exception):
    """Spring Boot 返回的结构化业务错误。"""

    def __init__(
        self,
        status_code: int,
        code: str,
        detail: str = "",
        request_id: str | None = None,
    ) -> None:
        self.status_code = status_code
        self.code = code
        self.detail = detail
        self.request_id = request_id
        super().__init__(f"backend error {status_code} {code}")


class BackendUnavailable(BackendError):
    """网络、超时或 5xx 导致的暂时不可用；调用方可以稍后重试。"""

    def __init__(self) -> None:
        super().__init__(503, "SERVICE_UNAVAILABLE", "后端服务暂时不可用。")


def _clean_params(params: dict[str, Any] | None) -> dict[str, Any] | None:
    if not params:
        return None
    cleaned = {key: value for key, value in params.items() if value is not None and value != ""}
    return cleaned or None


class BackendClient:
    def __init__(
        self,
        *,
        base_url: str,
        internal_token: str,
        timeout_seconds: float = 15.0,
        retry_attempts: int = 1,
        allow_demo_headers: bool = True,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._internal_token = internal_token
        self._retry_attempts = max(0, retry_attempts)
        self._allow_demo_headers = allow_demo_headers
        self._client = client or httpx.AsyncClient(
            timeout=httpx.Timeout(timeout_seconds),
            follow_redirects=False,
        )

    async def aclose(self) -> None:
        await self._client.aclose()

    def _headers(
        self,
        actor: ActorLike | None,
        idempotency_key: str | None,
    ) -> dict[str, str]:
        headers = {
            "Accept": "application/json",
            "X-Internal-Token": self._internal_token,
        }
        if actor is not None and self._allow_demo_headers:
            if actor.role == "customer":
                headers["X-Demo-Customer-Id"] = str(actor.actor_id)
            elif actor.role == "merchant":
                headers["X-Demo-Merchant-Id"] = str(actor.actor_id)
        if idempotency_key:
            headers["Idempotency-Key"] = idempotency_key
        return headers

    async def _request(
        self,
        method: str,
        path: str,
        *,
        actor: ActorLike | None = None,
        params: dict[str, Any] | None = None,
        body: dict[str, Any] | None = None,
        idempotency_key: str | None = None,
        retry: bool = False,
    ) -> Any:
        attempts = 1 + (self._retry_attempts if retry else 0)
        url = f"{self._base_url}{path}"
        headers = self._headers(actor, idempotency_key)
        for attempt in range(attempts):
            try:
                response = await self._client.request(
                    method,
                    url,
                    params=_clean_params(params),
                    json=body,
                    headers=headers,
                )
            except (httpx.TimeoutException, httpx.TransportError):
                if attempt + 1 < attempts:
                    await asyncio.sleep(0.05 * (attempt + 1))
                    continue
                _LOGGER.warning("backend_request_unavailable", extra={"method": method})
                raise BackendUnavailable() from None

            if response.status_code >= 500:
                if attempt + 1 < attempts:
                    await asyncio.sleep(0.05 * (attempt + 1))
                    continue
                _LOGGER.warning(
                    "backend_response_unavailable",
                    extra={"method": method, "statusCode": response.status_code},
                )
                raise BackendUnavailable()

            if response.status_code >= 400:
                raise self._error_from(response)

            if not response.content:
                return None
            try:
                return response.json()
            except ValueError:
                raise BackendError(
                    status_code=502,
                    code="INVALID_BACKEND_RESPONSE",
                    detail="后端响应不是合法 JSON。",
                ) from None

        raise BackendUnavailable()

    @staticmethod
    def _error_from(response: httpx.Response) -> BackendError:
        try:
            parsed = response.json()
        except ValueError:
            parsed = {}
        if not isinstance(parsed, dict):
            parsed = {}
        code = parsed.get("code")
        if not isinstance(code, str) or not code:
            code = "BACKEND_ERROR"
        detail = parsed.get("detail") if isinstance(parsed.get("detail"), str) else ""
        request_id = parsed.get("requestId") if isinstance(parsed.get("requestId"), str) else None
        return BackendError(response.status_code, code, detail, request_id)

    # --- customer context / catalog -------------------------------------

    async def get_customer_context(self, actor: ActorLike, customer_id: UUID) -> dict[str, Any]:
        return await self._request(
            "GET", f"/internal/v1/customers/{customer_id}/context", actor=actor, retry=True
        )

    async def get_store_policies(self, actor: ActorLike) -> list[dict[str, Any]]:
        return await self._request("GET", "/internal/v1/store-policies", actor=actor, retry=True)

    # ########################################################################
    # 商品查询 HTTP 客户端：通过内部接口访问 Spring Boot
    # 调用方：shopping/tools.py 中的商品查询工具
    # 请求地址：/internal/v1/catalog/products 及其按 ID 查询路径
    # 公共逻辑：_request 统一处理服务令牌、主体身份、超时、重试和错误映射
    # ########################################################################
    async def search_products(
        self,
        actor: ActorLike,
        *,
        q: str | None = None,
        category: str | None = None,
        limit: int | None = None,
        cursor: str | None = None,
    ) -> dict[str, Any]:
        """请求 Java 的商品搜索接口，对应 URL：/internal/v1/catalog/products。"""
        return await self._request(
            "GET",
            "/internal/v1/catalog/products",
            actor=actor,
            # 查询条件放进 URL query string；值为 None 的参数会由 _clean_params 去掉。
            params={"q": q, "category": category, "limit": limit, "cursor": cursor},
            # 查询商品是只读操作，网络临时失败时允许按配置重试。
            retry=True,
        )

    async def get_product(self, actor: ActorLike, product_id: UUID) -> dict[str, Any]:
        """按商品 ID 请求 Java 的商品详情接口，product_id 放在 URL 路径中。"""
        return await self._request(
            "GET", f"/internal/v1/catalog/products/{product_id}", actor=actor, retry=True
        )

    # --- cart / orders ---------------------------------------------------

    async def get_cart(self, actor: ActorLike, customer_id: UUID) -> dict[str, Any]:
        return await self._request(
            "GET", f"/internal/v1/customers/{customer_id}/cart", actor=actor, retry=True
        )

    async def add_cart_item(
        self,
        actor: ActorLike,
        customer_id: UUID,
        *,
        variant_id: UUID,
        quantity: int,
    ) -> dict[str, Any]:
        return await self._request(
            "POST",
            f"/internal/v1/customers/{customer_id}/cart/items",
            actor=actor,
            body={"variantId": str(variant_id), "quantity": quantity},
        )

    async def update_cart_item(
        self,
        actor: ActorLike,
        customer_id: UUID,
        *,
        item_id: UUID,
        quantity: int,
    ) -> dict[str, Any]:
        return await self._request(
            "PATCH",
            f"/internal/v1/customers/{customer_id}/cart/items/{item_id}",
            actor=actor,
            body={"quantity": quantity},
        )

    async def remove_cart_item(
        self,
        actor: ActorLike,
        customer_id: UUID,
        *,
        item_id: UUID,
    ) -> dict[str, Any]:
        return await self._request(
            "DELETE",
            f"/internal/v1/customers/{customer_id}/cart/items/{item_id}",
            actor=actor,
        )

    async def checkout_handoff(self, actor: ActorLike, customer_id: UUID) -> dict[str, Any]:
        return await self._request(
            "POST",
            f"/internal/v1/customers/{customer_id}/cart/checkout-handoff",
            actor=actor,
        )

    async def list_orders(
        self,
        actor: ActorLike,
        customer_id: UUID,
        *,
        limit: int | None = None,
        cursor: str | None = None,
    ) -> dict[str, Any]:
        return await self._request(
            "GET",
            f"/internal/v1/customers/{customer_id}/orders",
            actor=actor,
            params={"limit": limit, "cursor": cursor},
            retry=True,
        )

    async def get_order(self, actor: ActorLike, order_id: UUID) -> dict[str, Any]:
        return await self._request(
            "GET", f"/internal/v1/orders/{order_id}", actor=actor, retry=True
        )

    # --- merchant reads --------------------------------------------------

    async def get_merchant_context(self, actor: ActorLike, merchant_id: UUID) -> dict[str, Any]:
        return await self._request(
            "GET", f"/internal/v1/merchants/{merchant_id}/context", actor=actor, retry=True
        )

    async def get_analytics_overview(
        self,
        actor: ActorLike,
        merchant_id: UUID,
        *,
        from_iso: str,
        to_iso: str,
    ) -> dict[str, Any]:
        return await self._request(
            "GET",
            f"/internal/v1/merchants/{merchant_id}/analytics/overview",
            actor=actor,
            params={"from": from_iso, "to": to_iso},
            retry=True,
        )

    async def get_product_performance(
        self,
        actor: ActorLike,
        merchant_id: UUID,
        *,
        from_iso: str,
        to_iso: str,
    ) -> dict[str, Any]:
        return await self._request(
            "GET",
            f"/internal/v1/merchants/{merchant_id}/analytics/products",
            actor=actor,
            params={"from": from_iso, "to": to_iso},
            retry=True,
        )

    async def list_merchant_products(
        self,
        actor: ActorLike,
        merchant_id: UUID,
        *,
        q: str | None = None,
        category: str | None = None,
        status: str | None = None,
        limit: int | None = None,
        cursor: str | None = None,
    ) -> dict[str, Any]:
        return await self._request(
            "GET",
            f"/internal/v1/merchants/{merchant_id}/catalog/products",
            actor=actor,
            params={
                "q": q,
                "category": category,
                "status": status,
                "limit": limit,
                "cursor": cursor,
            },
            retry=True,
        )

    async def get_merchant_product(
        self, actor: ActorLike, merchant_id: UUID, product_id: UUID
    ) -> dict[str, Any]:
        return await self._request(
            "GET",
            f"/internal/v1/merchants/{merchant_id}/catalog/products/{product_id}",
            actor=actor,
            retry=True,
        )

    async def list_inventory(
        self,
        actor: ActorLike,
        merchant_id: UUID,
        *,
        limit: int | None = None,
        cursor: str | None = None,
    ) -> dict[str, Any]:
        return await self._request(
            "GET",
            f"/internal/v1/merchants/{merchant_id}/inventory",
            actor=actor,
            params={"limit": limit, "cursor": cursor},
            retry=True,
        )

    async def list_promotions(
        self,
        actor: ActorLike,
        merchant_id: UUID,
        *,
        limit: int | None = None,
        cursor: str | None = None,
    ) -> dict[str, Any]:
        return await self._request(
            "GET",
            f"/internal/v1/merchants/{merchant_id}/promotions",
            actor=actor,
            params={"limit": limit, "cursor": cursor},
            retry=True,
        )

    async def list_campaigns(
        self,
        actor: ActorLike,
        merchant_id: UUID,
        *,
        limit: int | None = None,
        cursor: str | None = None,
    ) -> dict[str, Any]:
        return await self._request(
            "GET",
            f"/internal/v1/merchants/{merchant_id}/campaigns",
            actor=actor,
            params={"limit": limit, "cursor": cursor},
            retry=True,
        )

    async def get_merchant_policies(
        self, actor: ActorLike, merchant_id: UUID
    ) -> list[dict[str, Any]]:
        return await self._request(
            "GET",
            f"/internal/v1/merchants/{merchant_id}/policies",
            actor=actor,
            retry=True,
        )

    async def list_changes(
        self,
        actor: ActorLike,
        merchant_id: UUID,
        *,
        status: str | None = None,
        limit: int | None = None,
        cursor: str | None = None,
    ) -> dict[str, Any]:
        return await self._request(
            "GET",
            f"/internal/v1/merchants/{merchant_id}/changes",
            actor=actor,
            params={"status": status, "limit": limit, "cursor": cursor},
            retry=True,
        )

    async def get_change(
        self, actor: ActorLike, merchant_id: UUID, change_id: UUID
    ) -> dict[str, Any]:
        return await self._request(
            "GET",
            f"/internal/v1/merchants/{merchant_id}/changes/{change_id}",
            actor=actor,
            retry=True,
        )

    async def create_change(
        self,
        actor: ActorLike,
        merchant_id: UUID,
        *,
        change_type: str,
        target_type: str,
        proposed_payload: dict[str, Any],
        rationale: str,
        target_id: UUID | None,
        base_version: int | None,
        idempotency_key: str,
    ) -> dict[str, Any]:
        body: dict[str, Any] = {
            "changeType": change_type,
            "targetType": target_type,
            "proposedPayload": proposed_payload,
            "rationale": rationale,
        }
        if target_id is not None:
            body["targetId"] = str(target_id)
        if base_version is not None:
            body["baseVersion"] = base_version
        return await self._request(
            "POST",
            f"/internal/v1/merchants/{merchant_id}/changes",
            actor=actor,
            body=body,
            idempotency_key=idempotency_key,
            retry=True,
        )

    # --- service-only ----------------------------------------------------

    async def get_interests(
        self,
        *,
        variant_id: UUID,
        since_iso: str,
        limit: int | None = None,
        cursor: str | None = None,
    ) -> dict[str, Any]:
        return await self._request(
            "GET",
            "/internal/v1/behavior/interests",
            params={
                "variantId": str(variant_id),
                "since": since_iso,
                "limit": limit,
                "cursor": cursor,
            },
            retry=True,
        )
