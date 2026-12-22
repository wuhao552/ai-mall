---
id: T-10
title: 导购 Agent 与共享会话运行时
workstream: ai
suggested_owner: ai-agent
owner: unassigned
status: todo
depends_on: [T-02, T-05, T-06, T-07, T-08, T-14]
integrates_with: [T-09, T-11]
---

# T-10 导购 Agent 与共享会话运行时

## 目标

建立可复用的会话运行时和流式 API，并在其上实现导购 Agent：能基于后端事实搜索、比较商品、管理购物车、查询订单/政策并完成结账交接。

## 范围

- 共享会话运行时（T-13 的商家 Agent 必须复用）：
  - `POST/GET /agent/v1/conversations`、消息历史和 `POST /agent/v1/conversations/{conversationId}/messages`；
  - 主体绑定、会话隔离、消息/`parts`/`meta` 持久化；回合和工具摘要写入 `messages.meta`，不再单建 `agent_runs`/`tool_calls` 表；
  - `clientMessageId` 去重，重复已完成消息返回 `DUPLICATE_CLIENT_MESSAGE`；
  - SSE 输出 [`docs/api-and-events.md`](../../docs/api-and-events.md) 定义的事件，最终事件为 `turn_complete` 或 `error`；
  - 请求超时、可取消、模型/工具失败映射、读取工具有限重试、写工具幂等；不把失败包装成成功。
  - 可注册 Agent 的接口；本任务只注册 `shopping`。`merchant` 频道在 T-13 注册前返回明确的未启用错误，不能假装已支持。
- 导购 Agent：
  - 采用 LangChain 完成模型调用、工具绑定和流式生成；模型/供应商适配复用 T-02 配置，不在业务代码中写死模型。
  - 提示词与技能：`search-discovery`、`purchase-research`、`planning-goals`、`cart-checkout`、`customer-care` 的 `SKILL.md`；`memory-personalization` 留给 T-11。
  - 工具（由客户端注入当前客户主体，模型不能选择 `customerId`）：
    `search_products`、`get_product`、`get_customer_context`、`get_cart`、`add_to_cart`、`update_cart_item`、`remove_cart_item`、`request_checkout_handoff`、`list_orders`、`get_order`、`get_store_policy`；
    展示工具：`present_product_cards`、`present_product_comparison`、`present_order_summary`、`present_checkout_handoff`、`present_store_policy`。
  - 展示工具只选择已读取到的实体；名称、价格、库存、结账 URL 等由服务端用后端最新事实补全并经 schema 校验后发出，模型填写的展示字段不得直接透传。
  - 结账工具只返回交接 URL；不存在支付工具或创建支付的路径。
  - 当前主体从会话绑定注入；工具调用和内部 API 客户端都不得接受模型传入的其他客户 ID。
- 接入 T-14 的输入隔离/输出校验/日志脱敏基础能力；为 T-11 的记忆上下文提供明确扩展点。
- 测试：
  - 用 fake model 验证工具选择、工具循环、SSE 事件序列和持久化；真实模型只作可选人工冒烟；
  - 越权/会话隔离、重复 `clientMessageId`、工具失败、模型超时、不可见商品、不可售规格；
  - 服务端补全与 UI payload 校验；模型尝试伪造价格/结账 URL 不会进入前端；
  - 确认没有暴露任何批准或直接写入商家数据的工具。
- 更新 AI 服务 README、工具说明和契约文档中实际落地的字段/事件。

## 不包含

- 记忆提取/注入的完整实现（T-11；本任务只提供扩展点）。
- 主动触达规则和动作 API（T-12）。
- 商家 Agent 和商家工具（T-13）。
- 前端界面、真实认证、官方托管 Agent 或 MCP。

## 交付物

- 共享会话运行时、SSE API、Agent 注册接口、导购 Agent、工具客户端、提示词和技能。
- 运行时/工具/SSE 测试和 fake model 测试夹具。
- 更新后的 README 和契约细节。

## 验收标准

- [ ] 消费者可在 `shopping` 会话中持续对话，消息和历史按会话归属正确保存；SSE 流始终以 `turn_complete` 或 `error` 结束。
- [ ] 用 fake model 可完成“搜索→比较→加购→结账交接→查询订单”的工具循环；每次写操作都能追溯到当前客户且具备幂等保护。
- [ ] `merchant` 频道在 T-13 注册前返回明确错误；共享运行时没有第二套重复实现。
- [ ] 模型无法通过参数切换客户/商家主体；展示载荷由服务端补水，模型伪造的金额、库存和 URL 不会出现。
- [ ] 重复 `clientMessageId`、工具失败、模型超时、越权读取都有稳定的错误/事件行为并经过测试。
- [ ] 测试不调用真实 LLM；真实模型的冒烟命令为可选且不会成为 CI 必过项。
- [ ] README 中的启动/测试命令已验证，未完成项明确列出。

## 依赖与协作

- 开工依赖 T-02、T-05、T-06、T-07、T-08、T-14。
- 与 T-14：接入其护栏、展示校验和脱敏组件，不自行复制一套。
- 与 T-09：`get_store_policy` 依赖其店铺政策读取接口；若开工时该接口尚未就绪，可先用端口替身并在最终验收前完成联调。
- 与 T-11：预留记忆读写/上下文扩展点，由 T-11 接入；本任务不实现记忆表逻辑。
- 与 T-13：提供共享运行时和 Agent 注册接口；T-13 复用，不另写会话 API。
- 与 T-12：提供模型适配/提示词组合能力；主动引擎只能做受限文案生成，不能重新实现会话循环。
- 与 T-15：前端按 SSE 契约接入；实现变更时同步更新契约。

## 参考

- [`docs/api-and-events.md`](../../docs/api-and-events.md) 第 3、4 节
- [`docs/architecture.md`](../../docs/architecture.md) 第 4.1 节
- [`docs/conventions.md`](../../docs/conventions.md) 第 4 节
- 参考项目 `shopping-agent/skills/`、`shopping-agent/core/` 与 `commerce-common/commerce_common/execution.py`、`presentation.py`、`streaming.py`（只读参考）
