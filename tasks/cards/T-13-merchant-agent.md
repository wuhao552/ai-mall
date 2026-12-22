---
id: T-13
title: 商家运营 Agent 与主动提醒
workstream: ai
suggested_owner: ai-agent
owner: unassigned
status: todo
depends_on: [T-02, T-05, T-09, T-10, T-12, T-14]
integrates_with: [T-06, T-08]
---

# T-13 商家运营 Agent 与主动提醒

## 目标

让商家通过对话读取经营事实、获得可执行的运营建议，并通过人工审批流程安全地修改商品、库存、促销或活动；同时为商家提供有依据的主动经营提醒。

## 范围

- 在 T-10 共享运行时注册 `merchant` 会话与 Agent（不复制会话 API）。
- 商家 Agent 提示词与五个技能目录：`performance-insights`、`catalog-listings`、`inventory-operations`、`pricing-promotions`、`marketing-campaigns`。
- 工具（主体从会话绑定注入；调用 T-09/T-06/T-08 的内部 API）：
  - 读取：`get_analytics_overview`、`get_product_performance`、`list_products`、`get_product`、`list_inventory`、`list_promotions`、`list_campaigns`、`get_staged_changes`、`get_staged_change`、`get_store_policies`；
  - 写入：仅 `create_staged_change`（创建 `PENDING` 变更；必须带目标当前版本/理由/幂等键）；
  - 展示：`present_change_preview`、`present_analytics_summary`、`present_inventory_summary`。
  - **不存在**批准、拒绝、直接改价、直接改库存或直接改商品的工具；提示词不能替代权限控制。
- 对话必须严格区分“建议/待审批/已应用”；读取不到事实时明确说明，不编造指标，不把创建成功说成审批成功。
- 商家主动提醒（注册到 T-12 的评估器/动作引擎，不另建调度）：
  - 低库存/缺货提醒（基于当前库存和安全库存，结合去重窗口）；
  - 销售异常提醒（配置化的对比窗口、最小订单量阈值和阈值方向；数据不足时不提醒）；
  - 可选的每日经营摘要（按商家时区、每日最多一次；没有数据时遵守策略，不群发）。
  - 主动提醒仅提供信息与入口，不自动创建/批准变更；变更仍由商家在对话或 console 中明确发起并审批。
  - 复用 T-12 的频控/去重/静默策略；商家侧站内运营提醒不套用客户营销同意，其参数由 T-14 的通用策略原语和商家策略定义。
- 测试（fake model）：
  - 经营问题得到后端计算的指标；工具失败不会伪造答案；
  - 创建商品/库存/促销/活动变更后状态为 `PENDING`；尝试调用批准接口的工具不存在且内部 API 拒绝；
  - 审批后下一次查询能看到新状态，模型不能提前断言已应用；
  - 商家数据作用域、主动提醒低库存/异常阈值/去重/频控、无数据时不提醒；
  - 展示块由服务端补水。
- 更新工具说明、README 和契约文档中的实际字段。

## 不包含

- 指标计算、审批应用和事件发布（T-09）。
- 会话运行时、SSE、通用策略/调度/动作存储（T-10/T-12/T-14）。
- 商家 console 页面（T-16）。
- 多商家/团队权限。

## 交付物

- 商家 Agent 注册、提示词、五个技能、工具客户端和展示工具。
- 商家主动提醒评估器（低库存、销售异常、摘要）并接入 T-12。
- 安全/行为测试和更新后的文档。

## 验收标准

- [ ] 商家可以在 `merchant` 会话中查询经营/商品/库存/促销/活动，返回的数字与后端指标一致且带时间范围/定义。
- [ ] Agent 创建的任何写入都只产生 `PENDING` 变更，工具清单没有批准/拒绝/直写；无法通过提示注入绕过。
- [ ] 创建变更、审批通过、审批被拒绝的结果在后续对话中正确区分；版本冲突/过期错误被提示而不是掩盖。
- [ ] 商家主动提醒复用 T-12 动作引擎，低库存/销售异常按配置触发，数据不足、频控命中或去重命中时不产生新动作。
- [ ] 消息和展示块只使用服务端事实；没有越权访问其他商家；测试不依赖真实 LLM。
- [ ] README、工具说明、决策和联调限制已更新。

## 依赖与协作

- 开工依赖 T-02、T-05、T-09、T-10、T-12、T-14。
- 与 T-09：使用其内部读取与变更 API；审批端点永不进入工具清单。
- 与 T-10：复用运行时、SSE 和模型配置。
- 与 T-12：通过评估器注册接口接入商家规则，并共用动作 API 与策略。
- 与 T-16：提供 SSE/展示块契约；前端消费审批结果，不依赖 Agent 断言。
- 与 T-06/T-08：通过 T-09/T-06 读取商品与库存；变更应用在 T-09。

## 参考

- [`docs/api-and-events.md`](../../docs/api-and-events.md) 第 2.2、3、4 节
- [`docs/architecture.md`](../../docs/architecture.md) 第 4.3 节
- [`docs/domain-model.md`](../../docs/domain-model.md) 第 2 节
- 参考项目 `merchant-agent/skills/`、`merchant-agent/core/merchant_agent/analysis.py`、`changes.py`（只读参考）
