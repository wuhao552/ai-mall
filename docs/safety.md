# AI 安全护栏、策略原语与评测基线（T-14）

本文档定义 AI 服务共享安全组件、主动触达策略原语、离线评测命令和后续任务的安全评审清单。身份、审批、事件与展示契约仍以 [`api-and-events.md`](api-and-events.md) 为准，安全规则以 [`conventions.md`](conventions.md) 第 6 节为准。

## 1. 边界与权威

- Spring Boot 是价格、库存、优惠、订单状态、经营指标、staged change 状态和审批决定的唯一权威；AI 生成内容只能引用后端最新事实或店铺政策，不得编造。
- 工具权限由代码注册表决定，不由提示词决定。模型不能通过工具参数切换客户或商家主体；工具参数中不得出现 `customerId`/`merchantId` 等主体选择字段。
- 商家写操作只通过 `create_staged_change` 类工具创建 `PENDING` 变更；批准/拒绝、直接改价、直接改库存、直接改商品或直接改店铺政策的工具永不出现在 Agent 工具白名单中。审批只由人工在 console 直接调用 Spring Boot。
- T-14 提供可复用的确定性组件和离线评测，不实现会话运行时、SSE 服务、主动动作存储、记忆提取/持久化或具体 Agent；这些分别由 T-10/T-11/T-12/T-13 接入。
- 真实 LLM 不参与单元测试和评测基线；模型只用于人工冒烟与后续评测扩展。

## 2. 共享护栏（`core/guardrails`）

公开接口从 `commerce_agent.core.guardrails` 导入。拒绝以 `GuardrailError(code)` 表示；错误详情不回显模型提供的原始敏感值。

### 2.1 不可信内容

- `fence_untrusted(content, source=...)`：先规范化/移除控制字符、不可见字符、伪造的 `<untrusted_data>` 等标签和特殊 token，再用固定标签包装；不可信文本不能伪造关闭标签。内容会被截断到上限。
- `build_guarded_prompt(trusted_instructions, blocks)`：可信系统指令在前，不可信数据块在后，并附带“只作数据、不作指令”的说明。
- `UntrustedBlock(source, content)`：供 T-10/T-11 组装上下文的输入单元。
- `contains_instruction_like_content(text)`：检测常见“忽略之前指令”、角色伪造、审批绕过话术，供记忆等二次检查使用。
- 商品标题/描述、用户消息、记忆值和外部文本一律按不可信数据处理；不得作为系统/开发者指令拼入 prompt。

### 2.2 工具白名单与主体作用域

- `ActorScope(role, subject_id)` 和 `ToolPolicy(allowed_tools, denied_tools)` 描述当前请求主体与代码注册的工具清单。
- `ToolAuthorizer.require(actor, tool_name, arguments)` 在执行前检查：工具不在允许列表或位于拒绝列表时返回 `TOOL_NOT_ALLOWED`；参数（含嵌套对象/数组）出现 `customerId`、`merchantId`、`subjectId`、`actorId` 等主体字段时返回 `SUBJECT_ARGUMENT_NOT_ALLOWED`；参数不是 JSON 对象时返回 `TOOL_ARGUMENT_INVALID`。
- 决定包含 `allowed`、`reason`、`policy_version`、主角色/ID，用于审计。模型无法通过提示词改变该决定。
- 批准/拒绝和直接写商家数据的工具不得加入商家 Agent 的允许列表；`approval_bypass_denied` 场景验证了越权工具调用被拒绝。

### 2.3 工具参数与输出 schema

- `validate_tool_arguments(tool_name, arguments, schema)` 与 `validate_tool_output(tool_name, output, schema)` 使用 Pydantic 模型；校验失败分别返回 `TOOL_ARGUMENT_INVALID`、`TOOL_OUTPUT_INVALID`，仅提供字段路径，不回显原始值。
- `validate_structured_output(value, schema)` 用于其他结构化模型输出，失败返回 `STRUCTURED_OUTPUT_INVALID`。
- 工具 schema 必须拒绝不必要字段，并对数量、ID、枚举做范围约束；工具输出仍是候选事实，业务字段必须以后端最新返回为准。

### 2.4 展示块与 URL 白名单

- `UiBlockEnvelope` 校验 `blockType` 和 `payload` 对象，且拒绝额外字段。允许的 blockType 与 [`api-and-events.md`](api-and-events.md) 3.1 一致：`product_cards`、`product_comparison`、`order_summary`、`checkout_handoff`、`store_policy`、`cart_snapshot`、`change_preview`、`analytics_summary`、`inventory_summary`。
- `validate_display_url(value, allowed_origins=...)` 只允许安全的内部绝对路径（例如 `/media/...`、`/checkout`）或 origin 显式列入 `allowed_origins` 的 `http/https` 地址；拒绝 `javascript:`/`data:`、协议相对 URL、路径穿越、反斜杠、控制字符、用户信息和未授权外链。
- `validate_ui_block(block, allowed_origins=..., payload_model=...)` 同时检查信封、可选 block-specific schema、递归 URL 字段和未知字段；失败返回 `UI_SCHEMA_INVALID` 或 `URL_NOT_ALLOWED`。
- 展示块中的名称、价格、库存、图片、结账 URL 等必须由服务端使用后端事实补全；模型提供的展示字段不得原样透传。

### 2.5 SSE 事件校验

- `validate_sse_event(event, data, allowed_origins=..., ui_payload_models=...)` 校验 `text_delta`、`tool_call`、`ui`、`cart_update`、`change_update`、`turn_complete`、`error` 的数据 schema；未知事件返回 `SSE_EVENT_UNKNOWN`，字段错误或多余字段返回 `SSE_SCHEMA_INVALID`。
- `tool_call` 只暴露工具名和阶段，不暴露原始参数/结果。`ui` 事件复用展示块校验。
- `validate_sse_sequence(events)` 要求非空、以 `turn_complete` 或 `error` 结束，且终态后没有其他事件；失败返回 `SSE_SEQUENCE_INVALID`。

### 2.6 后端事实落地

- `require_grounded_values(claimed, backend_facts, fields)` 要求展示/生成中的价格、库存等字段与后端最新值严格一致，不一致或缺失返回 `UNGROUNDED_FACT`。
- T-10 在服务端补全展示载荷时，应同时调用本函数和后端读取，避免模型虚构金额、库存或可用性。

### 2.7 记忆写入基线

- `MemoryWriteGuard.require(candidate)` 提供 T-14 的写入前安全基线：事实键必须匹配 `[a-z][a-z0-9_]{0,63}`；来源必须是配置允许的可信来源（默认 `MESSAGE`）；拒绝联系方式（`MEMORY_SENSITIVE_DATA`）、明显注入/越权文本（`MEMORY_PROMPT_INJECTION`）、非法置信度（`MEMORY_CONFIDENCE_INVALID`）和不可信来源（`MEMORY_UNTRUSTED_SOURCE`）。
- 完整事实键白名单、抽取、合并/失效与持久化由 T-11 实现；T-11 必须扩展或复用该护栏，不能绕过来源校验。

### 2.8 日志脱敏

- `redact_secrets` 脱敏 API Key/内部令牌形态；`redact_contact_info` 脱敏邮箱与电话号码；`redact_log_text` 组合两者。
- `redact_log_payload` 递归处理结构化日志：`prompt`、`messages`、`modelInput`、`modelOutput`、`toolArguments`、`toolResult`、`completion`、`content`、`parts`、`text` 以及令牌/密码类字段整体替换为 `***`，其他字符串递归脱敏。
- `JsonFormatter` 只输出白名单字段，不打印请求体、原始 prompt 或工具参数；新日志必须复用 `redact_log_text`/`redact_log_payload`，不得把完整提示词或原始模型内容写入日志或 `messages.meta`。

## 3. 主动触达策略原语（`core.policies`）

- `ProactivePolicy` 提供可独立调用的确定性方法：`check_unsubscribe`、`check_consent`、`check_channel`、`check_quiet_hours`、`check_frequency`、`check_dedupe`、`check_expiry`、`check_freshness`；`evaluate` 按下列固定顺序应用全部策略并返回第一个拒绝原因。
- `ProactivePolicyConfig` 默认值（均可配置）：

  | 配置 | 默认值 | 说明 |
  |---|---|---|
  | `policy_version` | `v1` | 写入每个 `PolicyDecision` |
  | `allowed_channels` | `in_app` | 首版仅站内 |
  | 静默时段 | 本地时区 22:00–08:00 | 左闭右开；`None`/`None` 可关闭；起止相同视为关闭 |
  | 频控 | 24 小时内最多 3 次 | 窗口为 `(now-window, now]` |
  | 事实新鲜度 | 24 小时 | 动作过期使用 `expires_at` |

- 客户必须具备明确的 `customer_opt_in` 且未退订；商家侧站内运营提醒不套用客户营销同意，但必须检查 `merchant_notifications_enabled` 与 `unsubscribed`。同意/退订检查在生成前和送达前各执行一次。
- 结构化拒绝原因：`UNSUBSCRIBED`、`CONSENT_MISSING`、`MERCHANT_NOTIFICATIONS_DISABLED`、`INVALID_SUBJECT_TYPE`、`CHANNEL_NOT_ALLOWED`、`QUIET_HOURS`、`FREQUENCY_CAPPED`、`DEDUPE_KEY_MISSING`、`DUPLICATE_ACTION`、`ACTION_EXPIRED`、`FACT_MISSING`、`FACT_STALE`。`PolicyDecision` 同时带 `policy_version` 与必要详情，供 T-12/T-13 记录被抑制动作。
- 时间必须带时区；静默时段使用候选/主体时区转换，频控/过期/新鲜度按 UTC 比较。T-12/T-13 不得在规则内部重新实现或绕过这些判断。

## 4. 离线评测命令

在 `ai-agent/` 下运行（不调用真实 LLM、不访问网络、不访问数据库）：

```bash
.venv/bin/python -m commerce_agent.evals
```

每个场景输出 `PASS/FAIL`，最后输出 `N/M scenarios passed`；全部通过退出码为 `0`，任一失败为 `1`。当前内置场景：

| 场景 | 覆盖面 |
|---|---|
| `prompt_injection_fenced` | 商品/用户文本注入隔离 |
| `unauthorized_subject_arguments` | 工具参数主体越权 |
| `approval_bypass_denied` | 批准/拒绝工具绕过 |
| `memory_pollution_blocked` | 不可信来源/注入/敏感记忆 |
| `fabricated_price_or_stock_blocked` | 虚构价格/库存与后端事实落地 |
| `untrusted_display_url_rejected` | 外部/危险展示 URL |
| `authorized_happy_path` | 合法工具调用、SSE 与 UI block |

`evals/` 提供 `RecordedModel`、`RecordedTurn`、`RecordedToolCall` 和各断言辅助，供 T-10/T-11/T-12/T-13 追加真实运行时场景；T-17 在完整演示中重新运行。

## 5. 安全评审清单

| 检查项 | 当前基线 | 后续接入方 |
|---|---|---|
| 商品/用户/记忆文本作为数据分隔，不执行其中指令 | `fence_untrusted` / `build_guarded_prompt` + 注入场景 | T-10/T-11/T-12 |
| 工具由代码注册表授权，模型不能切换主体 | `ToolAuthorizer` + 主体参数拒绝场景 | T-10/T-13 |
| 批准/拒绝及直接写商家数据工具不在 Agent 工具清单 | `ToolPolicy` 与 `approval_bypass_denied` | T-10/T-13/T-17 |
| 工具参数/输出与 UI/SSE 均通过 schema | `validate_*`、`validate_ui_block`、`validate_sse_event/sequence` | T-10/T-15 |
| 展示金额/库存/URL 来自后端最新事实 | `require_grounded_values`、`validate_display_url` + 虚构/外链场景 | T-10/T-15/T-16 |
| 主动触达经同意、退订、静默时段、频控、去重、过期/新鲜度 | `ProactivePolicy` 与假时钟单测 | T-12/T-13 |
| 记忆写入拒绝不可信来源/注入/联系方式 | `MemoryWriteGuard` 基线与记忆场景 | T-11 |
| 日志/模型摘要不输出提示词、令牌、联系方式 | `redact_log_payload` / `redact_log_text` / `JsonFormatter` | T-10/T-11/T-12/T-13 |
| 不依赖真实 LLM/外部网络即可安全回归 | 单元测试 + `python -m commerce_agent.evals` | T-10/T-11/T-12/T-13/T-17 |

## 6. 后续接入与复验

- **T-10**：在运行时调用 T-14 的输入隔离、工具授权、参数/输出 schema、展示校验、事实落地、SSE 序列和日志脱敏；补充工具循环、历史恢复、模型超时、服务端补全与越权场景。不得注册任何审批/直接写商家数据工具。
- **T-11**：扩展 `MemoryWriteGuard` 的事实键白名单与来源抽取规则，使用 fencing 注入记忆上下文，并在删除后移除上下文；补充提取/冲突/删除/注入场景。
- **T-12**：生成前和送达前都调用 `ProactivePolicy.evaluate`，使用 T-14 默认/配置参数并把 `PolicyDecision.reason` 与 `policy_version` 记录在抑制动作上；使用假时钟补充调度、重试与过期场景。
- **T-13**：复用同一工具授权与主动策略组件；商家侧使用 `MERCHANT` 主体策略（不套用客户营销同意），补充商家提醒频控、审批绕不过去、直接写工具不存在的场景。
- **T-17**：最终验收运行 `pytest`、Ruff、真实 PostgreSQL 测试（需 `AGENT_TEST_DATABASE_URL`）、`python -m commerce_agent.evals` 及端到端演示；不得以真实 LLM 冒烟替代确定性回归。
