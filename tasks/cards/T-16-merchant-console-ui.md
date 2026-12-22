---
id: T-16
title: 商家 console 界面
workstream: frontend
suggested_owner: frontend-agent
owner: unassigned
status: review
depends_on: [T-03]
integrates_with: [T-06, T-09, T-12, T-13]
---

# T-16 商家 console 界面

> 当前进展（2026-12-22）：全部页面、审批流程、行内拟方案、`Ctrl+K`、展示块和交互测试已完成，待评审。只在演示模式和 mock 测试下验证过；尚未与 Spring Boot 联调，AI 服务的对话与主动动作接口（T-12、T-13）尚不存在。 改版后对话中的变更卡片除了引导到审批页，也可以直接打开同一个确认框；仍需人工二次确认并携带幂等键，不会自动审批。

## 目标

实现商家侧的运营工作台：查看经营概览与主动提醒、与运营 Agent 对话、审阅 diff 并明确批准/拒绝变更，以及浏览商品、库存、促销和活动。

## 范围

- 在 `frontend/apps/merchant`（T-03 创建的商家应用）中实现 `/merchant` 功能区：
  - `/merchant`：经营概览（时间范围、GMV、订单数、销量、低库存、待审批数、活跃促销/活动等）；显示指标定义与数据来源；
  - `/merchant/assistant`：商家 Agent 对话；
  - `/merchant/approvals`：待审批/历史变更列表与详情，展示目标当前快照和服务端计算的 diff；
  - `/merchant/catalog`：商品与规格只读列表/详情；
  - `/merchant/inventory`：库存与安全库存只读列表；
  - `/merchant/promotions`：促销与活动只读列表（可用 tabs）。
- 身份：读取 `VITE_DEMO_MERCHANT_ID`，在 merchant API 和 `/agent` 请求中带 `X-Demo-Merchant-Id`；集中封装，不在组件中散落。
- 审批交互（本任务重点）：
  - 只有用户明确点击并在确认对话框中确认后才调用 approve/reject；
  - 每次提交生成并携带 `Idempotency-Key`；请求中禁用按钮，防止重复点击；
  - 展示 `PENDING`/`APPLIED`/`REJECTED`/`EXPIRED` 状态、理由、目标与拟议内容；批准/拒绝后刷新变更与受影响列表；
  - 处理 `409`（目标版本变化、已过期、已决定、幂等冲突）：明确告知未生效原因并刷新当前数据，不能伪装成功；
  - 不在页面任何位置自动批准，不提供直接改价/改库存/改商品的普通 CRUD 绕行入口。
- Agent 对话：
  - 使用 T-10 运行时和 T-13 的商家频道；解析流式文本与 `change_preview`、`analytics_summary`、`inventory_summary`；
  - 变更预览块显示状态并引导到审批页；不在对话中自动执行审批；
  - 显示“建议/待审批/已应用”的区别；错误和版本冲突给出下一步动作。
- 主动经营提醒：
  - 轮询 `/agent/v1/proactive-actions`（merchant 主体），展示低库存/销售异常/经营摘要等条目；
  - 支持 ack/dismiss 与内部深链，不渲染不可信 HTML/URL。
- 可访问性与质量：
  - 数据密集页面的 loading/empty/error、表格可键盘操作、对比度、窄屏降级；
  - 金额、百分比与日期范围格式一致；指标定义可访问；
  - 中文界面；错误信息面向商家而不是内部异常。
- 测试（mock API/SSE）：
  - 概览/列表/错误状态；
  - 审批确认、幂等头、按钮禁用、409 处理；
  - Agent 块渲染与审批引导；
  - 主动动作卡片与 ack/dismiss。

## 不包含

- storefront（T-15）。
- 真实认证、多商家切换、员工角色/权限分层。
- 后端业务逻辑、AI Agent、支付/结算。
- 删除或改写 `web-shared` 的公共组件契约（需先通知 T-15）。

## 交付物

- `/merchant` 全部页面、路由、图表/表格、审批和对话组件及 API/SSE 接入。
- 更新后的 merchant README/运行说明。

## 验收标准

- [ ] 用本地 demo 商家身份可查看经营概览、商品、库存、促销、活动和主动提醒；金额/指标口径来自后端返回，不自行重算。
- [ ] 审批列表显示 diff 和状态；只有点击确认并携带幂等键才提交；提交中按钮禁用；重复提交不会产生第二次应用。
- [ ] `409` 和过期/已决定冲突会给出明确未生效提示并刷新；不存在自动批准、直接写商品/价格/库存的 UI 路径。
- [ ] 商家 Agent 对话可流式显示，`change_preview` 能引导到审批页；不同意把“创建成功”显示为“已应用”。
- [ ] 主动动作卡片按后端数据渲染、支持 ack/dismiss；不会加载外部 HTML 或任意 URL。
- [ ] 组件/交互测试、lint、测试和生产构建通过；真实服务联调结果/未完成点明确记录（最终由 T-17 汇总）。

## 依赖与协作

- 开工依赖 T-03；可在真实 API 就绪前基于契约/mock 开发。
- 联调依赖 T-06（商品/库存读取）、T-09（分析、变更、审批）、T-12（主动动作 API）、T-13（商家 Agent 与提醒）。
- 与 T-15 共享 `frontend/packages/web-shared` 的组件与 API/SSE 客户端；公共组件语义变更需协调。
- 与 T-09 对齐 diff/审批 DTO 和 409 语义；与 T-13 对齐展示块。

## 参考

- [`docs/api-and-events.md`](../../docs/api-and-events.md) 第 2.2、3、4 节
- [`docs/architecture.md`](../../docs/architecture.md) 第 4.3 节
- [`docs/conventions.md`](../../docs/conventions.md) 第 5、6 节
- 参考项目 `examples/retail/merchant-web/`、`merchant-agent/runtime-agent-sdk/main.py` 的审批控制台交互（只读参考）
