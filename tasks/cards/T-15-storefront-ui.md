---
id: T-15
title: 消费者端 storefront 界面
workstream: frontend
suggested_owner: frontend-agent
owner: unassigned
status: review
depends_on: [T-03]
integrates_with: [T-06, T-07, T-08, T-10, T-11, T-12]
---

# T-15 消费者端 storefront 界面

> 当前进展（2026-12-22）：全部页面、展示块、主动提醒、同意与记忆、行为事件和交互测试已完成，待评审。只在演示模式和 mock 测试下验证过；尚未与 Spring Boot 联调，AI 服务的对话、记忆、主动动作接口（T-10 至 T-12）尚不存在。 新增的 `shopping_plan` 清单块只有前端实现，需 T-10 把它加入 AI 服务白名单后才能真正下发。

## 目标

实现消费者从发现商品到向导购 Agent 咨询、加购、获取结账交接、查看订单和接收主动提醒的完整界面，同时让同意与记忆对用户可控。

## 范围

- 在 `frontend/apps/storefront`（T-03 创建的消费者应用）中实现 storefront 功能区及路由：
  - `/`：商品发现（搜索、分类筛选、带主图的商品卡片、分页/加载更多）；
  - `/products/:productId`：规格选择、商品图片、价格/库存可售性、加购、发起咨询；
  - `/cart`：数量调整、删除、服务端金额与小计/优惠/总计、结账交接按钮；
  - `/checkout`：演示用确认页（调用创建订单 API，标注无支付），处理交接 URL 返回的跳转；
  - `/orders`（或等价列表+详情）：当前客户订单及状态；
  - `/assistant`：与购物助手对话的主界面；商品详情/购物车可带上下文进入；
  - `/account/preferences`：主动触达同意开关、记忆列表与删除。
- 请求与身份：
  - 使用 `frontend/packages/web-shared` 的 API 客户端和 SSE 解析器；
  - 从本地环境读取 `VITE_DEMO_CUSTOMER_ID`，按契约在 storefront 的受保护请求和 `/agent` 请求中带 `X-Demo-Customer-Id`；生产替换点集中封装，不散落在组件里。
  - 价格用最小货币单位转换为本地化货币显示；不自行重算优惠。
- 助手界面：
  - 创建/继续 `shopping` 会话，显示消息历史；发送时生成 `clientMessageId`，防止重复点击；
  - 流式显示 `text_delta`；按 blockType 注册表渲染 `product_cards`、`product_comparison`、`order_summary`、`checkout_handoff`、`store_policy`、`cart_snapshot`；
  - 处理 `tool_call`、`cart_update`、`turn_complete`、`error` 与断线；未知 blockType 回退为文本；不渲染任意 HTML/不信任的 URL；
  - 加购/更新购物车后使购物车 Query 缓存失效；结账交接块用后端返回的 URL。
- 主动提醒：
  - 打开页面、窗口重新获得焦点时按约定轮询 `/agent/v1/proactive-actions`；
  - 以适合的卡片展示标题、正文、有效期和内部 deepLink；用户查看/点击后 ack，忽略后 dismiss；
  - 不对动作做自动弹窗轰炸；无动作/已过期时不显示。
- 行为事件与同意：
  - 商品卡片和详情渲染后端 `images[]` 的 `url`/`alt`/`width`/`height`；图片来自本地 `/media/products/...` 资源，不依赖外链或自行拼接路径；
  - 在商品浏览、搜索、加购/移除、请求结账、打开助手时调用 `/api/v1/events` 上报白名单事件，使用 `crypto.randomUUID()` 作为事件 ID，避免重复触发；不发送 PII；
  - 同意 UI 读取 `/api/v1/me/consents`，切换 `purpose=proactive_outreach`、`channel=in_app` 后以后端返回为准；
  - 记忆列表/删除对接 T-11 的 `/agent/v1/memories`，删除后刷新状态。
- 交互质量：
  - loading/empty/error/未登录（缺少 demo 身份）状态；可重试的错误给出下一步动作；
  - 键盘可操作、语义化标签、可见焦点、可截断长文本；移动端布局；
  - 中文界面文案；不把内部错误码直接展示给用户。
- 测试（mock API/SSE，不依赖真实模型或后端）：
  - 商品/购物车/订单渲染与金额格式；
  - 助手流式文本、UI 块、cart_update、错误/未知块、重发保护；
  - 同意开关、主动动作卡片 ack/dismiss、记忆删除；
  - 关键页面可访问性与空/错状态。

## 不包含

- 商家 console（T-16）。
- 支付、真实地址/物流、注册登录、密码/OIDC。
- 后端或 AI 业务逻辑实现；不把 mock 数据带入生产路径。
- 大改 `web-shared` 的公共配置/组件基础而不通知 T-16。

## 交付物

- storefront 全部页面、路由、功能组件、hooks 和 API/SSE 接入代码。
- 与 T-11/T-12 对接的展示组件及测试。
- 更新后的 storefront README/运行说明。

## 验收标准

- [ ] 按 README 启动 storefront 应用并配置本地 demo 客户后，可以搜索/浏览商品、选择规格、加购、修改/删除条目、看到服务端计算的金额并进入结账交接/演示确认页。
- [ ] 助手可创建/刷新会话、流式显示回复并渲染约定的所有 storefront UI 块；未知块安全降级；错误不会卡住输入。
- [ ] 主动动作只通过 API 显示，支持 ack/dismiss；关闭同意后不会显示新的主动动作；深链仅使用服务端返回的内部路径。
- [ ] 行为事件按白名单和幂等 ID 上报；同意和记忆的读取/删除与后端/AI 接口一致。
- [ ] loading/empty/error、键盘操作与移动端布局检查通过；无 `dangerouslySetInnerHTML` 或模型文本直出为 HTML。
- [ ] 组件/交互测试、lint、测试和生产构建通过；与真实服务的联调结果/未完成点明确记录（最终由 T-17 汇总）。

## 依赖与协作

- 开工依赖 T-03；可在真实后端/AI 完成前基于契约与 mock 开发。
- 联调依赖 T-06（商品）、T-07（身份/同意/行为事件）、T-08（购物车/订单）、T-10（导购 SSE）、T-11（记忆）、T-12（主动动作）。
- 与 T-16 共享 `frontend/packages/web-shared` 的组件和 API/SSE 客户端，但不能在没有沟通的情况下改变其语义。
- 与 T-07 对齐行为事件白名单与重复触发处理；与 T-10/T-12 对齐 SSE/动作 payload。

## 参考

- [`docs/api-and-events.md`](../../docs/api-and-events.md) 第 2.1、3 节
- [`docs/conventions.md`](../../docs/conventions.md) 第 5、6 节
- [`docs/architecture.md`](../../docs/architecture.md) 第 4.1、4.2 节
- 参考项目 `examples/retail/storefront-web/`、`examples/web-shared/` 的导购界面组织（只读参考；不复制 Next.js/ACME 数据）
