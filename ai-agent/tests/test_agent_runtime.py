from __future__ import annotations

from copy import deepcopy
from datetime import timedelta
from uuid import uuid4

from langchain_core.messages import AIMessageChunk, ToolMessage

from commerce_agent.clients import BackendActor, BackendError
from commerce_agent.core.config import Settings
from commerce_agent.core.guardrails import SseEvent, validate_sse_sequence
from commerce_agent.core.llm import LLMTimeoutError
from commerce_agent.schemas.ui import UI_PAYLOAD_MODELS
from commerce_agent.services.agent_runtime import AgentRuntime
from tests.fakes import (
    BASE_TIME,
    CUSTOMER_ID,
    MERCHANT_ID,
    PRODUCT_ID,
    VARIANT_ID,
    FakeBackend,
    FakeConversationStore,
    FakeLLM,
    FakeMemoryService,
    make_analytics,
    make_conversation,
    make_user_message,
    parse_sse,
    product_detail,
    tool_call_chunk,
)


def _clock():
    return BASE_TIME + timedelta(seconds=5)


async def _collect(
    runtime: AgentRuntime,
    store: FakeConversationStore,
    *,
    memory_service: FakeMemoryService | None = None,
    trace_id: str = "trace-test",
) -> str:
    conversation = store.conversation
    actor = BackendActor(
        "customer" if conversation.channel == "shopping" else "merchant",
        CUSTOMER_ID if conversation.channel == "shopping" else MERCHANT_ID,
    )
    chunks: list[str] = []
    async for chunk in runtime.stream_turn(
        actor=actor,
        conversation=conversation,
        user_message=make_user_message(conversation_id=conversation.id, created_at=BASE_TIME),
        store=store,
        memory_service=memory_service,
        trace_id=trace_id,
    ):
        chunks.append(chunk)
    return "".join(chunks)


def _validate(events: list[tuple[str, dict]], settings: Settings) -> None:
    validate_sse_sequence(
        [SseEvent(name, data) for name, data in events],
        allowed_origins=(settings.frontend_origin,),
        ui_payload_models=UI_PAYLOAD_MODELS,
    )


async def test_shopping_tool_loop_streams_and_persists_server_filled_ui(
    settings: Settings,
) -> None:
    backend = FakeBackend()
    llm = FakeLLM(
        [
            [tool_call_chunk("search_products", {"q": "咖啡机"}, call_id="call_search")],
            [
                tool_call_chunk(
                    "get_product",
                    {"productId": str(PRODUCT_ID)},
                    call_id="call_get",
                )
            ],
            [
                tool_call_chunk(
                    "present_product_cards",
                    {
                        "items": [
                            {
                                "productId": str(PRODUCT_ID),
                                "variantId": str(VARIANT_ID),
                                "reason": "适合新手",
                            }
                        ]
                    },
                    call_id="call_present",
                )
            ],
            [
                AIMessageChunk(
                    content="推荐这款咖啡机。",
                    usage_metadata={
                        "input_tokens": 10,
                        "output_tokens": 5,
                        "total_tokens": 15,
                    },
                )
            ],
        ]
    )
    store = FakeConversationStore()
    memory = FakeMemoryService(
        facts=[
            {
                "factKey": "budget_max_minor",
                "value": {"amountMinor": 200000, "currency": "CNY"},
                "confidence": 0.9,
            }
        ]
    )
    runtime = AgentRuntime(llm=llm, backend=backend, settings=settings, clock=_clock)

    raw = await _collect(runtime, store, memory_service=memory)
    events = parse_sse(raw)
    names = [name for name, _ in events]

    assert names[-1] == "turn_complete"
    assert names.count("tool_call") == 6
    assert names.count("ui") == 1
    _validate(events, settings)

    ui = next(data for name, data in events if name == "ui")
    assert ui["blockType"] == "product_cards"
    card = ui["payload"]["items"][0]
    # 模型只选了 ID 和理由；名称/价格/库存/图片来自后端最新事实。
    assert card["productId"] == str(PRODUCT_ID)
    assert card["title"] == "拾光 Signature 意式半自动咖啡机"
    assert card["priceMinor"] == 159900
    assert card["available"] is True
    assert card["imageUrl"] == "/media/products/coffee-machine.webp"
    assert card["reason"] == "适合新手"

    turn_complete = next(data for name, data in events if name == "turn_complete")
    assert turn_complete["usage"] == {"inputTokens": 10, "outputTokens": 5}

    assert len(store.assistant_messages) == 1
    assistant = store.assistant_messages[0]
    assert any(
        part.get("type") == "ui" and part.get("blockType") == "product_cards"
        for part in assistant.parts
    )
    assert any(
        part.get("type") == "text" and "推荐这款咖啡机" in str(part.get("text"))
        for part in assistant.parts
    )
    assert assistant.meta["provider"] == "fake"
    assert assistant.meta["model"] == "fake-model"
    assert assistant.meta["finishReason"] == "stop"
    assert assistant.meta["traceId"] == "trace-test"
    assert assistant.meta["usage"] == {"inputTokens": 10, "outputTokens": 5}
    assert [entry["toolName"] for entry in assistant.meta["tools"]] == [
        "search_products",
        "get_product",
        "present_product_cards",
    ]

    assert [call["name"] for call in backend.calls].count("search_products") == 1
    assert any(
        call["name"] == "get_product" and call["role"] == "customer" for call in backend.calls
    )

    bound_names = {tool.name for tool in llm.tools}
    assert "present_product_cards" in bound_names
    assert "approve_staged_change" not in bound_names
    assert "reject_staged_change" not in bound_names
    assert "create_staged_change" not in bound_names

    assert llm.bound is not None
    first_system_message = llm.bound.calls[0][0]
    assert first_system_message.type == "system"
    assert '<untrusted_data source="customer_memory">' in str(first_system_message.content)
    assert "budget_max_minor" in str(first_system_message.content)
    assert "200000" in str(first_system_message.content)

    assert memory.context_calls == 1
    assert len(memory.extracted) == 1
    assert memory.extracted[0][0] == "customer"
    assert memory.extracted[0][1] == "帮我找一台咖啡机"
    assert memory.commits == 1
    assert memory.rollbacks == 0


async def test_model_cannot_call_approval_tool_or_switch_subject(
    settings: Settings,
) -> None:
    backend = FakeBackend()
    llm = FakeLLM(
        [
            [
                AIMessageChunk(
                    content="",
                    tool_calls=[
                        {
                            "name": "approve_staged_change",
                            "args": {"changeId": str(uuid4())},
                            "id": "call_approve",
                            "type": "tool_call",
                        },
                        {
                            "name": "search_products",
                            "args": {
                                "q": "咖啡机",
                                "customerId": str(CUSTOMER_ID),
                            },
                            "id": "call_switch",
                            "type": "tool_call",
                        },
                    ],
                )
            ],
            [AIMessageChunk(content="没有权限执行这些操作。")],
        ]
    )
    store = FakeConversationStore()
    runtime = AgentRuntime(llm=llm, backend=backend, settings=settings, clock=_clock)

    raw = await _collect(runtime, store)
    events = parse_sse(raw)
    names = [name for name, _ in events]

    assert names[-1] == "turn_complete"
    _validate(events, settings)
    phases = [data["phase"] for name, data in events if name == "tool_call"]
    assert phases == ["started", "failed", "started", "failed"]
    assert backend.calls == []

    assert len(store.assistant_messages) == 1
    assert store.assistant_messages[0].meta["tools"] == [
        {"toolName": "approve_staged_change", "status": "failed", "errorCode": "TOOL_NOT_ALLOWED"},
        {
            "toolName": "search_products",
            "status": "failed",
            "errorCode": "SUBJECT_ARGUMENT_NOT_ALLOWED",
        },
    ]

    assert llm.bound is not None
    tool_messages = [message for message in llm.bound.calls[1] if isinstance(message, ToolMessage)]
    assert len(tool_messages) == 2
    assert "TOOL_NOT_ALLOWED" in str(tool_messages[0].content)
    assert "SUBJECT_ARGUMENT_NOT_ALLOWED" in str(tool_messages[1].content)


async def test_llm_timeout_emits_error_and_does_not_persist_assistant(
    settings: Settings,
) -> None:
    llm = FakeLLM([LLMTimeoutError()])
    store = FakeConversationStore()
    runtime = AgentRuntime(llm=llm, backend=FakeBackend(), settings=settings, clock=_clock)

    raw = await _collect(runtime, store)
    events = parse_sse(raw)

    assert [name for name, _ in events] == ["error"]
    data = events[0][1]
    assert data["code"] == "SERVICE_UNAVAILABLE"
    assert data["retryable"] is True
    assert "LLM_TIMEOUT" not in raw
    assert store.assistant_messages == []
    assert store.commits == 0


async def test_truncated_model_output_without_visible_text_emits_error(
    settings: Settings,
) -> None:
    llm = FakeLLM(
        [
            [
                AIMessageChunk(
                    content="",
                    response_metadata={
                        "finish_reason": "max_tokens",
                        "normalized_finish_reason": "length",
                    },
                )
            ]
        ]
    )
    store = FakeConversationStore()
    runtime = AgentRuntime(llm=llm, backend=FakeBackend(), settings=settings, clock=_clock)

    raw = await _collect(runtime, store)
    events = parse_sse(raw)

    assert [name for name, _ in events] == ["error"]
    assert events[0][1]["code"] == "LLM_RESPONSE_TRUNCATED"
    assert events[0][1]["retryable"] is True
    assert store.assistant_messages == []
    assert store.commits == 0


async def test_thinking_only_reply_emits_error_instead_of_empty_assistant(
    settings: Settings,
) -> None:
    llm = FakeLLM(
        [
            [
                AIMessageChunk(
                    content=[{"type": "thinking", "thinking": "先分析一下，但还没有组织回答。"}],
                    response_metadata={
                        "finish_reason": "end_turn",
                        "normalized_finish_reason": "stop",
                    },
                )
            ]
        ]
    )
    store = FakeConversationStore()
    runtime = AgentRuntime(llm=llm, backend=FakeBackend(), settings=settings, clock=_clock)

    raw = await _collect(runtime, store)
    events = parse_sse(raw)

    assert [name for name, _ in events] == ["error"]
    assert events[0][1]["code"] == "LLM_EMPTY_RESPONSE"
    assert events[0][1]["retryable"] is True
    assert store.assistant_messages == []
    assert store.commits == 0


async def test_truncated_reply_with_partial_text_reports_length_finish_reason(
    settings: Settings,
) -> None:
    llm = FakeLLM(
        [
            [
                AIMessageChunk(
                    content="先给出一部分方案，",
                    response_metadata={
                        "finish_reason": "max_tokens",
                        "normalized_finish_reason": "length",
                    },
                )
            ]
        ]
    )
    store = FakeConversationStore()
    runtime = AgentRuntime(llm=llm, backend=FakeBackend(), settings=settings, clock=_clock)

    raw = await _collect(runtime, store)
    events = parse_sse(raw)

    assert [name for name, _ in events][-1] == "turn_complete"
    assert events[-1][1]["finishReason"] == "length"
    assert len(store.assistant_messages) == 1
    assistant = store.assistant_messages[0]
    assert assistant.meta["finishReason"] == "length"
    assert any(
        part.get("type") == "text" and "先给出一部分方案" in str(part.get("text"))
        for part in assistant.parts
    )


async def test_tool_failure_is_returned_to_model_and_turn_still_completes(
    settings: Settings,
) -> None:
    backend = FakeBackend(delete_missing=True)
    llm = FakeLLM(
        [
            [
                tool_call_chunk(
                    "get_product",
                    {"productId": str(PRODUCT_ID)},
                    call_id="call_get",
                )
            ],
            [AIMessageChunk(content="这个商品暂时买不到。")],
        ]
    )
    store = FakeConversationStore()
    runtime = AgentRuntime(llm=llm, backend=backend, settings=settings, clock=_clock)

    raw = await _collect(runtime, store)
    events = parse_sse(raw)
    names = [name for name, _ in events]

    assert names[-1] == "turn_complete"
    assert [data["phase"] for name, data in events if name == "tool_call"] == [
        "started",
        "failed",
    ]
    assert len(store.assistant_messages) == 1
    assert store.assistant_messages[0].meta["tools"][0]["errorCode"] == "NOT_FOUND"

    assert llm.bound is not None
    tool_messages = [message for message in llm.bound.calls[1] if isinstance(message, ToolMessage)]
    assert len(tool_messages) == 1
    assert '"code": "NOT_FOUND"' in str(tool_messages[0].content)


async def test_memory_extraction_failure_does_not_fail_completed_turn(
    settings: Settings,
) -> None:
    memory = FakeMemoryService(fail=True)
    store = FakeConversationStore()
    llm = FakeLLM([[AIMessageChunk(content="好的。")]])
    runtime = AgentRuntime(llm=llm, backend=FakeBackend(), settings=settings, clock=_clock)

    raw = await _collect(runtime, store, memory_service=memory)
    events = parse_sse(raw)

    assert [name for name, _ in events][-1] == "turn_complete"
    assert len(store.assistant_messages) == 1
    assert len(memory.extracted) == 1
    assert memory.commits == 0
    assert memory.rollbacks == 1


async def test_tool_loop_limit_emits_error_and_does_not_pretend_success(
    settings: Settings,
) -> None:
    limited_settings = settings.model_copy(update={"agent_max_tool_iterations": 1})
    llm = FakeLLM([[tool_call_chunk("search_products", {"q": "咖啡机"}, call_id="call_search")]])
    store = FakeConversationStore()
    runtime = AgentRuntime(llm=llm, backend=FakeBackend(), settings=limited_settings, clock=_clock)

    raw = await _collect(runtime, store)
    events = parse_sse(raw)

    assert [name for name, _ in events] == ["error"]
    assert events[0][1]["code"] == "TOOL_LOOP_LIMIT"
    assert store.assistant_messages == []


async def test_model_forged_display_fields_are_rejected(settings: Settings) -> None:
    backend = FakeBackend()
    llm = FakeLLM(
        [
            [tool_call_chunk("search_products", {"q": "咖啡机"}, call_id="call_search")],
            [
                tool_call_chunk(
                    "present_product_cards",
                    {
                        "items": [
                            {
                                "productId": str(PRODUCT_ID),
                                "priceMinor": 1,
                            }
                        ]
                    },
                    call_id="call_forge",
                )
            ],
            [AIMessageChunk(content="已经为你找到商品。")],
        ]
    )
    store = FakeConversationStore()
    runtime = AgentRuntime(llm=llm, backend=backend, settings=settings, clock=_clock)

    raw = await _collect(runtime, store)
    events = parse_sse(raw)

    assert [name for name, _ in events].count("ui") == 0
    failed = [data for name, data in events if name == "tool_call" and data["phase"] == "failed"]
    assert [data["toolName"] for data in failed] == ["present_product_cards"]
    assert store.assistant_messages[0].meta["tools"][-1]["errorCode"] == "TOOL_ARGUMENT_INVALID"

    assert llm.bound is not None
    tool_messages = [message for message in llm.bound.calls[2] if isinstance(message, ToolMessage)]
    assert '"code": "TOOL_ARGUMENT_INVALID"' in str(tool_messages[-1].content)


async def test_merchant_inventory_read_then_create_change_stays_pending(
    settings: Settings,
) -> None:
    backend = FakeBackend()
    llm = FakeLLM(
        [
            [tool_call_chunk("list_inventory", {"limit": 100}, call_id="call_inventory")],
            [
                tool_call_chunk(
                    "create_staged_change",
                    {
                        "changeType": "INVENTORY_ADJUST",
                        "targetId": str(VARIANT_ID),
                        "proposedPayload": {"availableQty": 20},
                        "rationale": "补货到 20 件",
                        "baseVersion": 3,
                    },
                    call_id="call_change",
                )
            ],
            [AIMessageChunk(content="已提交审批，等待你在审批页确认。")],
        ]
    )
    store = FakeConversationStore(conversation=make_conversation(channel="merchant"))
    runtime = AgentRuntime(llm=llm, backend=backend, settings=settings, clock=_clock)

    raw = await _collect(runtime, store)
    events = parse_sse(raw)
    names = [name for name, _ in events]

    assert names[-1] == "turn_complete"
    _validate(events, settings)
    change_update = next(data for name, data in events if name == "change_update")
    assert change_update["change"]["status"] == "PENDING"

    assert len(backend.changes) == 1
    assert backend.changes[0]["status"] == "PENDING"
    assert backend.changes[0]["changeType"] == "INVENTORY_ADJUST"
    create_call = next(call for call in backend.calls if call["name"] == "create_change")
    assert create_call["baseVersion"] == 3
    assert create_call["targetType"] == "PRODUCT_VARIANT"
    assert create_call["idempotencyKey"]

    bound_names = {tool.name for tool in llm.tools}
    assert "create_staged_change" in bound_names
    assert "list_inventory" in bound_names
    for forbidden in (
        "approve_staged_change",
        "reject_staged_change",
        "apply_staged_change",
        "update_inventory",
        "update_price",
    ):
        assert forbidden not in bound_names

    assert len(store.assistant_messages) == 1
    tool_names = [entry["toolName"] for entry in store.assistant_messages[0].meta["tools"]]
    assert tool_names == ["list_inventory", "create_staged_change"]


async def test_shopping_cart_checkout_and_orders_loop(settings: Settings) -> None:
    order_id = uuid4()
    order = {
        "id": str(order_id),
        "customerId": str(CUSTOMER_ID),
        "merchantId": str(MERCHANT_ID),
        "status": "CONFIRMED",
        "items": [
            {
                "productId": str(PRODUCT_ID),
                "variantId": str(VARIANT_ID),
                "sku": "SG-COF-001",
                "productTitle": "拾光 Signature 意式半自动咖啡机",
                "variantTitle": "哑光黑 · 15 巴",
                "imageUrl": "/media/products/coffee-machine.webp",
                "unitPriceMinor": 159900,
                "quantity": 1,
                "lineTotalMinor": 159900,
                "currency": "CNY",
            }
        ],
        "subtotalMinor": 159900,
        "discountMinor": 0,
        "totalMinor": 159900,
        "currency": "CNY",
        "createdAt": BASE_TIME.isoformat().replace("+00:00", "Z"),
        "confirmedAt": BASE_TIME.isoformat().replace("+00:00", "Z"),
    }
    backend = FakeBackend(orders=[order])
    llm = FakeLLM(
        [
            [tool_call_chunk("search_products", {"q": "咖啡机"}, call_id="call_search")],
            [
                tool_call_chunk(
                    "get_product",
                    {"productId": str(PRODUCT_ID)},
                    call_id="call_get",
                )
            ],
            [
                tool_call_chunk(
                    "add_to_cart",
                    {"variantId": str(VARIANT_ID), "quantity": 1},
                    call_id="call_add",
                )
            ],
            [tool_call_chunk("request_checkout_handoff", {}, call_id="call_handoff")],
            [tool_call_chunk("present_checkout_handoff", {}, call_id="call_present_handoff")],
            [tool_call_chunk("list_orders", {"limit": 5}, call_id="call_orders")],
            [
                tool_call_chunk(
                    "present_order_summary",
                    {"orderId": str(order_id)},
                    call_id="call_present_order",
                )
            ],
            [AIMessageChunk(content="已经加入购物车，结账入口和最近订单都准备好了。")],
        ]
    )
    store = FakeConversationStore()
    runtime = AgentRuntime(llm=llm, backend=backend, settings=settings, clock=_clock)

    raw = await _collect(runtime, store)
    events = parse_sse(raw)
    names = [name for name, _ in events]

    assert names[-1] == "turn_complete"
    _validate(events, settings)
    assert "cart_update" in names
    assert [data["blockType"] for name, data in events if name == "ui"] == [
        "checkout_handoff",
        "order_summary",
    ]
    assert not [data for name, data in events if name == "tool_call" and data["phase"] == "failed"]

    added = next(call for call in backend.calls if call["name"] == "add_cart_item")
    assert added["role"] == "customer"
    assert added["variantId"] == str(VARIANT_ID)
    assert added["quantity"] == 1
    assert any(
        call["name"] == "checkout_handoff" and call["role"] == "customer" for call in backend.calls
    )
    assert any(call["name"] == "get_order" and call["role"] == "customer" for call in backend.calls)

    assert len(store.assistant_messages) == 1
    assistant = store.assistant_messages[0]
    assert any(
        part.get("type") == "ui" and part.get("blockType") == "checkout_handoff"
        for part in assistant.parts
    )
    assert any(
        part.get("type") == "ui" and part.get("blockType") == "order_summary"
        for part in assistant.parts
    )
    assert [entry["toolName"] for entry in assistant.meta["tools"]] == [
        "search_products",
        "get_product",
        "add_to_cart",
        "request_checkout_handoff",
        "present_checkout_handoff",
        "list_orders",
        "present_order_summary",
    ]


async def test_shopping_comparison_and_plan_loop(settings: Settings) -> None:
    second_product_id = "10000000-0000-4000-8000-000000000002"
    second_variant_id = "20000000-0000-4000-8000-000000000010"
    second_product = deepcopy(product_detail())
    second_product["id"] = second_product_id
    second_product["title"] = "拾光 Playroom 太阳系科普海报套装（4 张）"
    second_product["attributes"] = {"brand": "拾光", "theme": "太空"}
    second_product["variants"] = [
        {
            "id": second_variant_id,
            "sku": "SG-POSTER-001",
            "title": "4 张套装",
            "attributes": {"color": "多色"},
            "priceMinor": 6900,
            "currency": "CNY",
            "available": True,
        }
    ]

    class TwoProductBackend(FakeBackend):
        def __init__(self) -> None:
            super().__init__()
            self.products = {
                str(PRODUCT_ID): product_detail(),
                second_product_id: second_product,
            }

        async def get_product(self, actor, product_id):
            self._record("get_product", actor, productId=str(product_id))
            product = self.products.get(str(product_id))
            if product is None:
                raise BackendError(404, "NOT_FOUND")
            return deepcopy(product)

    llm = FakeLLM(
        [
            [
                tool_call_chunk(
                    "get_product",
                    {"productId": str(PRODUCT_ID)},
                    call_id="call_get_1",
                )
            ],
            [
                tool_call_chunk(
                    "get_product",
                    {"productId": second_product_id},
                    call_id="call_get_2",
                )
            ],
            [
                tool_call_chunk(
                    "present_product_comparison",
                    {"productIds": [str(PRODUCT_ID), second_product_id]},
                    call_id="call_compare",
                )
            ],
            [
                tool_call_chunk(
                    "present_shopping_plan",
                    {
                        "title": "咖啡角第一步",
                        "steps": [
                            {
                                "label": "咖啡机",
                                "productId": str(PRODUCT_ID),
                                "variantId": str(VARIANT_ID),
                            }
                        ],
                    },
                    call_id="call_plan",
                )
            ],
            [AIMessageChunk(content="两款商品的差异和搭配建议如下。")],
        ]
    )
    store = FakeConversationStore()
    runtime = AgentRuntime(llm=llm, backend=TwoProductBackend(), settings=settings, clock=_clock)

    raw = await _collect(runtime, store)
    events = parse_sse(raw)
    names = [name for name, _ in events]

    assert names[-1] == "turn_complete"
    _validate(events, settings)
    assert [data["blockType"] for name, data in events if name == "ui"] == [
        "product_comparison",
        "shopping_plan",
    ]
    assert not [data for name, data in events if name == "tool_call" and data["phase"] == "failed"]
    comparison = next(
        data for name, data in events if name == "ui" and data["blockType"] == "product_comparison"
    )
    assert [item["title"] for item in comparison["payload"]["items"]] == [
        product_detail()["title"],
        second_product["title"],
    ]
    labels = {
        attribute["label"]: attribute["values"] for attribute in comparison["payload"]["attributes"]
    }
    assert labels["主题"] == [None, "太空"]
    plan = next(
        data for name, data in events if name == "ui" and data["blockType"] == "shopping_plan"
    )
    assert plan["payload"]["totalMinor"] == 159900
    assert plan["payload"]["currency"] == "CNY"


async def test_merchant_analytics_and_change_status_preview(
    settings: Settings,
) -> None:
    change_id = uuid4()
    applied_change_id = uuid4()
    backend = FakeBackend(
        analytics=lambda from_iso, to_iso: make_analytics(
            from_iso, to_iso, gmv_minor=123400, order_count=4
        )
    )
    backend.changes.append(
        {
            "id": str(change_id),
            "merchantId": str(MERCHANT_ID),
            "changeType": "INVENTORY_ADJUST",
            "targetType": "PRODUCT_VARIANT",
            "targetId": str(VARIANT_ID),
            "rationale": "集成测试变更",
            "status": "REJECTED",
            "requestedByType": "AGENT",
            "requestedById": str(MERCHANT_ID),
            "idempotencyKey": "test-key",
            "baseVersion": 3,
            "proposedPayload": {"availableQty": 12},
            "currentTarget": None,
            "diff": [],
        }
    )
    backend.changes.append(
        {
            "id": str(applied_change_id),
            "merchantId": str(MERCHANT_ID),
            "changeType": "VARIANT_PRICE_UPDATE",
            "targetType": "PRODUCT_VARIANT",
            "targetId": str(VARIANT_ID),
            "rationale": "已批准的测试变更",
            "status": "APPLIED",
            "requestedByType": "AGENT",
            "requestedById": str(MERCHANT_ID),
            "idempotencyKey": "test-key-applied",
            "baseVersion": 2,
            "proposedPayload": {"priceMinor": 149900},
            "currentTarget": None,
            "diff": [],
        }
    )
    llm = FakeLLM(
        [
            [tool_call_chunk("get_analytics_overview", {"days": 7}, call_id="call_analytics")],
            [
                tool_call_chunk(
                    "present_analytics_summary",
                    {"days": 7},
                    call_id="call_present_analytics",
                )
            ],
            [
                tool_call_chunk(
                    "get_staged_change",
                    {"changeId": str(change_id)},
                    call_id="call_change",
                )
            ],
            [
                tool_call_chunk(
                    "present_change_preview",
                    {"changeId": str(change_id)},
                    call_id="call_present_change",
                )
            ],
            [
                tool_call_chunk(
                    "get_staged_change",
                    {"changeId": str(applied_change_id)},
                    call_id="call_applied_change",
                )
            ],
            [
                tool_call_chunk(
                    "present_change_preview",
                    {"changeId": str(applied_change_id)},
                    call_id="call_present_applied_change",
                )
            ],
            [AIMessageChunk(content="经营指标如下，已拒绝和已应用的变更状态都在这里。")],
        ]
    )
    store = FakeConversationStore(conversation=make_conversation(channel="merchant"))
    runtime = AgentRuntime(llm=llm, backend=backend, settings=settings, clock=_clock)

    raw = await _collect(runtime, store)
    events = parse_sse(raw)
    names = [name for name, _ in events]

    assert names[-1] == "turn_complete"
    _validate(events, settings)
    assert [data["blockType"] for name, data in events if name == "ui"] == [
        "analytics_summary",
        "change_preview",
        "change_preview",
    ]
    assert not [data for name, data in events if name == "tool_call" and data["phase"] == "failed"]
    summary = next(
        data for name, data in events if name == "ui" and data["blockType"] == "analytics_summary"
    )
    assert summary["payload"]["metrics"]["gmvMinor"] == 123400
    assert summary["payload"]["metrics"]["orderCount"] == 4
    assert summary["payload"]["from"].endswith("Z")
    previews = [
        data for name, data in events if name == "ui" and data["blockType"] == "change_preview"
    ]
    assert [preview["payload"]["change"]["status"] for preview in previews] == [
        "REJECTED",
        "APPLIED",
    ]


async def test_merchant_stale_version_is_reported(settings: Settings) -> None:
    backend = FakeBackend()

    async def conflict(*_args, **_kwargs):
        raise BackendError(409, "STALE_TARGET_VERSION")

    backend.create_change = conflict  # type: ignore[method-assign]
    llm = FakeLLM(
        [
            [tool_call_chunk("list_inventory", {"limit": 100}, call_id="call_inv")],
            [
                tool_call_chunk(
                    "create_staged_change",
                    {
                        "changeType": "INVENTORY_ADJUST",
                        "targetId": str(VARIANT_ID),
                        "proposedPayload": {"availableQty": 12},
                        "rationale": "补货",
                        "baseVersion": 3,
                    },
                    call_id="call_change",
                )
            ],
            [AIMessageChunk(content="目标版本已变化，请重新读取库存后再提交。")],
        ]
    )
    store = FakeConversationStore(conversation=make_conversation(channel="merchant"))
    runtime = AgentRuntime(llm=llm, backend=backend, settings=settings, clock=_clock)

    raw = await _collect(runtime, store)
    events = parse_sse(raw)
    names = [name for name, _ in events]

    assert names[-1] == "turn_complete"
    assert "change_update" not in names
    failed = [data for name, data in events if name == "tool_call" and data["phase"] == "failed"]
    assert [data["toolName"] for data in failed] == ["create_staged_change"]
    assert backend.changes == []
    assert store.assistant_messages[0].meta["tools"][-1]["errorCode"] == ("STALE_TARGET_VERSION")

    assert llm.bound is not None
    tool_messages = [message for message in llm.bound.calls[2] if isinstance(message, ToolMessage)]
    assert '"code": "STALE_TARGET_VERSION"' in str(tool_messages[-1].content)


async def test_shopping_full_flow_from_search_to_orders_in_one_loop(
    settings: Settings,
) -> None:
    order_id = uuid4()
    second_product_id = "10000000-0000-4000-8000-000000000002"
    second_variant_id = "20000000-0000-4000-8000-000000000010"
    second_product = deepcopy(product_detail())
    second_product["id"] = second_product_id
    second_product["title"] = "拾光 Playroom 太阳系科普海报套装（4 张）"
    second_product["attributes"] = {"brand": "拾光", "theme": "太空"}
    second_product["variants"] = [
        {
            "id": second_variant_id,
            "sku": "SG-POSTER-001",
            "title": "4 张套装",
            "attributes": {"color": "多色"},
            "priceMinor": 6900,
            "currency": "CNY",
            "available": True,
        }
    ]
    order = {
        "id": str(order_id),
        "customerId": str(CUSTOMER_ID),
        "merchantId": str(MERCHANT_ID),
        "status": "CONFIRMED",
        "items": [],
        "subtotalMinor": 0,
        "discountMinor": 0,
        "totalMinor": 0,
        "currency": "CNY",
    }

    class TwoProductBackend(FakeBackend):
        def __init__(self) -> None:
            super().__init__(orders=[order])
            self.products = {
                str(PRODUCT_ID): product_detail(),
                second_product_id: second_product,
            }

        async def get_product(self, actor, product_id):
            self._record("get_product", actor, productId=str(product_id))
            product = self.products.get(str(product_id))
            if product is None:
                raise BackendError(404, "NOT_FOUND")
            return deepcopy(product)

    def tool(name: str, arguments: dict, call_id: str) -> dict:
        return {"name": name, "args": arguments, "id": call_id, "type": "tool_call"}

    llm = FakeLLM(
        [
            [
                AIMessageChunk(
                    content="",
                    tool_calls=[
                        tool("search_products", {"q": "咖啡机"}, "call_search"),
                        tool(
                            "get_product",
                            {"productId": str(PRODUCT_ID)},
                            "call_get_1",
                        ),
                        tool(
                            "get_product",
                            {"productId": second_product_id},
                            "call_get_2",
                        ),
                    ],
                )
            ],
            [
                AIMessageChunk(
                    content="",
                    tool_calls=[
                        tool(
                            "present_product_comparison",
                            {"productIds": [str(PRODUCT_ID), second_product_id]},
                            "call_compare",
                        ),
                        tool(
                            "present_shopping_plan",
                            {
                                "title": "咖啡角第一步",
                                "steps": [
                                    {
                                        "label": "咖啡机",
                                        "productId": str(PRODUCT_ID),
                                        "variantId": str(VARIANT_ID),
                                    }
                                ],
                            },
                            "call_plan",
                        ),
                        tool(
                            "add_to_cart",
                            {"variantId": second_variant_id, "quantity": 1},
                            "call_add",
                        ),
                    ],
                )
            ],
            [
                AIMessageChunk(
                    content="",
                    tool_calls=[
                        tool("request_checkout_handoff", {}, "call_handoff"),
                        tool("list_orders", {"limit": 5}, "call_orders"),
                    ],
                )
            ],
            [
                AIMessageChunk(
                    content="",
                    tool_calls=[
                        tool(
                            "present_checkout_handoff",
                            {},
                            "call_present_handoff",
                        ),
                        tool(
                            "present_order_summary",
                            {"orderId": str(order_id)},
                            "call_present_order",
                        ),
                    ],
                )
            ],
            [AIMessageChunk(content="比较、搭配、加购、结账交接和订单查询都已完成。")],
        ]
    )
    store = FakeConversationStore()
    backend = TwoProductBackend()
    runtime = AgentRuntime(llm=llm, backend=backend, settings=settings, clock=_clock)

    raw = await _collect(runtime, store)
    events = parse_sse(raw)
    names = [name for name, _ in events]

    assert names[-1] == "turn_complete"
    _validate(events, settings)
    assert not [data for name, data in events if name == "tool_call" and data["phase"] == "failed"]
    assert [data["blockType"] for name, data in events if name == "ui"] == [
        "product_comparison",
        "shopping_plan",
        "checkout_handoff",
        "order_summary",
    ]
    assert "cart_update" in names
    assert any(call["name"] == "search_products" for call in backend.calls)
    added = next(call for call in backend.calls if call["name"] == "add_cart_item")
    assert added["role"] == "customer"
    assert added["variantId"] == second_variant_id
    assert any(call["name"] == "checkout_handoff" for call in backend.calls)
    assert any(call["name"] == "get_order" for call in backend.calls)
    assert len(store.assistant_messages) == 1
    assert len(store.assistant_messages[0].meta["tools"]) == 10
