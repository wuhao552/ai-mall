# ai-agent

FastAPI + LangChain 的 Agent 服务，Python 包 `commerce_agent`，源码位于 `src/commerce_agent/`。它拥有 `agent` 数据库，负责导购与商家 Agent、会话运行时、记忆、主动引擎和离线评测。

> 当前状态（2026-12-23）：T-02/T-05/T-14 基础与 T-10–T-13 业务实现已完成，待评审。会话/SSE、导购与商家 Agent、工具、记忆、主动引擎与事件消费均已落地并通过 pytest；已在本机与 Spring Boot、storefront、merchant 完成真实模式联调，无头浏览器验证了对话、记忆与主动动作；真实 LLM 冒烟为可选步骤。最终容器/CI/可重复演示属 T-17。

## 职责与边界

- 提供 `/agent/v1/**` 给 React 使用，提供 `/internal/v1/**` 给 Spring Boot 投递事件。
- 只通过 `clients/` 调用 Spring Boot 的 `/internal/v1/**` 读取/改变业务状态；不连接或迁移 `commerce` 数据库。
- 商家写操作只创建 `PENDING` staged change，不能批准、拒绝或直接改业务数据。
- 主体由会话绑定注入，工具参数不能切换客户/商家；工具权限由代码注册表决定。
- 不处理真实支付；结账只获取交接 URL。
- 不使用生产级真实认证（首版在 `local` profile 使用 demo 主体头；非 local 拒绝）。
- 通用 AI 模块只负责模型调用、模型切换和稳定的错误映射，不包含业务提示词、工具或业务事实计算。

## 已实现的内容

### 通用模型适配层

`core/llm/` 以 LangChain `ChatAnthropic` 作为当前已注册的供应商适配器，通过 Anthropic Messages 协议调用模型，因此也可以连接提供 Anthropic 兼容端点的 DeepSeek、千问等模型：

- `base.py`：`LLMConfig` 与 `LLMError` 等稳定错误类型；密钥使用 `SecretStr`。
- `anthropic.py`：按配置构建 `ChatAnthropic`，不写死模型、API Key 或端点。
- `registry.py`：provider 注册表和 `build_chat_model()`；业务代码不直接依赖供应商 SDK。
- `service.py`：`LLMService` 统一提供 `ainvoke()`、`astream()`、`bind_tools()` 与 `with_structured_output()`，并把供应商异常映射为超时、限流、不可用、认证/配置错误等不泄露上游内容的错误。

模型切换方式：

- 同一协议内更换模型：只改 `LLM_MODEL`（必要时改 `LLM_BASE_URL`）。
- 更换协议/供应商：在 `core/llm/` 增加适配器并在 `registry.py` 注册工厂，Agent 与会话代码不改。
- 主备切换：配置 `LLM_FALLBACK_PROVIDER`、`LLM_FALLBACK_MODEL`、`LLM_FALLBACK_API_KEY`、`LLM_FALLBACK_BASE_URL`（四项必须同时配置）。主模型在尚未输出任何分片前调用失败（超时、限流、认证、5xx 等）时，会自动用相同消息和工具绑定调用备用模型一次并记录 `llm_fallback_used` 日志；若已经输出部分文本则直接返回错误，避免拼接两段回答。备用模型复用主模型的温度、超时、输出上限与重试配置。

默认 `.env.example` 主模型为 DeepSeek 官方 Anthropic 兼容端点（`LLM_THINKING=disabled`、`LLM_EFFORT=high`），备用模型示例为千问AI平台的 Anthropic 兼容端点并复用同一组思考模式与推理强度配置。参考：[DeepSeek Anthropic API](https://api-docs.deepseek.com/guides/anthropic_api)、[千问 Anthropic Messages API](https://platform.qianwenai.com/docs/api-reference/chat/anthropic)。

### 服务基础

- FastAPI 工厂入口 `commerce_agent.main:create_app`，使用 `uvicorn --factory` 启动。
- `/healthz` 不访问外部依赖；`/readyz` 检查 `agent` 数据库，能连接时返回 200，否则返回 503 的 RFC 9457 错误。
- 统一错误响应使用 `application/problem+json`，包含 `type`、`title`、`status`、`detail`、`instance`、`code`，参数校验错误附加 `errors`。
- 请求 ID 从 `X-Request-Id` 继承（仅接受 1–128 个字母、数字、`.`、`_`、`-`），缺失或非法时生成；响应头回传该 ID。
- 日志为单行 JSON，至少包含 `timestamp`、`level`、`service`、`logger`、`message`，请求日志附带 `requestId`、`method`、`path`、`statusCode`、`durationMs`。不记录请求体、提示词、令牌或完整异常信息，并对误入日志的密钥形态做脱敏。
- SQLAlchemy 2 异步引擎（`psycopg` 驱动）、`async_sessionmaker` 与 `get_db_session` FastAPI 依赖，以及 Alembic 基线和 `0002_agent_core_tables`。`0001_baseline` 不创建业务表；`0002` 创建 `conversations`、`messages`、`memory_facts`、`proactive_actions`、`processed_events` 五张表及其约束、索引，不单建 `agent_runs`/`tool_calls`。

### 身份与鉴权依赖

- `AGENT_ENV=local` 时，受保护接口从 `X-Demo-Customer-Id` 或 `X-Demo-Merchant-Id` 解析唯一主体，两个头同时出现、缺失或 UUID 非法时返回清晰的 4xx 错误。
- 非 `local` 环境忽略 demo 头并拒绝未认证请求；生产认证不在当前范围。
- `/internal/v1/**` 要求 `X-Internal-Token` 并只接受 `INTERNAL_AGENT_TOKEN`（Spring Boot → AI 方向）。比较使用恒定时间比较。
- `/agent/v1/**` 提供会话、消息/SSE、记忆和主动动作 API；`/internal/v1/events` 接收 Spring Boot outbox。具体状态码、字段和错误契约见 [`docs/api-and-events.md`](../docs/api-and-events.md)。

### 会话、Agent 与主动能力（T-10–T-13）

- **会话与 SSE**：提供 `POST/GET /agent/v1/conversations`、`GET /agent/v1/conversations/{id}/messages`、`POST .../messages`。消息 `content` 为 1–4000 字符，`clientMessageId` 去重（重复返回 `409 DUPLICATE_CLIENT_MESSAGE`）；历史默认最新在前返回 20 条，游标翻页。SSE 事件为 `text_delta`、`tool_call`（仅名称/阶段）、`ui`、`cart_update`、`change_update`、`turn_complete`、`error`，结尾必须为 `turn_complete` 或 `error`。详细契约见 [`docs/api-and-events.md`](../docs/api-and-events.md)。
- **共享运行时**：`services/agent_runtime.py` 按频道取得注册的 Agent，绑定工具并用 LangChain 流式生成；回合与工具摘要写入 `messages.meta`，最终文本/UI 块写入 `messages.parts`，历史窗口由 `AGENT_HISTORY_LIMIT` 控制。回合内相同写工具与参数命中缓存；参数、工具输出、SSE 和 UI 均经过 T-14 校验；模型超时、工具失败、循环上限、消息重复与主体越权都有稳定的错误或工具结果，不伪装成功。读工具按配置重试，购物车等写工具不自动重试；`create_staged_change` 的幂等键由运行时生成，由后端去重。
- **导购 Agent**（`agents/shopping/`）：商品搜索/详情、客户上下文、购物车读取与增改删、结账交接、订单与店铺政策查询；展示工具生成 `product_cards`、`product_comparison`、`shopping_plan`、`order_summary`、`checkout_handoff`、`store_policy`。名称、价格、库存、图片和结账 URL 都来自后端最新事实，模型只选择已读实体/范围与推荐理由。提示词与 6 个技能位于 `prompts/system.md` 和 `skills/*/SKILL.md`。
- **商家 Agent**（`agents/merchant/`）：经营概览/商品表现、商品/库存/促销/活动/政策读取、变更读取与 `create_staged_change`；展示 `change_preview`、`analytics_summary`、`inventory_summary`。唯一写工具只创建 `PENDING` 变更，工具表不含批准、拒绝、直接改价、直接改库存或直接改商品的工具；变更是否生效只能通过后续读取或审批结果确认。提示词与 5 个技能位于对应目录。
- **记忆**（`memory/`）：白名单事实键为 `budget_max_minor`（`{amountMinor, currency}`）与 `preferred_category`（`{category}`）。只从用户明确陈述做确定性抽取；命中注入检测的整条消息不提取；`MemoryWriteGuard` 拒绝不可信来源、联系方式、注入文本和非法置信度；同键冲突先失效旧 `ACTIVE` 再写入新值，重复值幂等。`GET /agent/v1/memories` 只返回当前主体有效且未过期的记忆，`DELETE` 是按主体隔离的幂等软删除，删除后不再注入；记忆上下文通过不可信数据 fence 进入系统提示词，抽取失败只记日志、不影响已完成回合。
- **主动引擎**（`proactive/`）：`POST /internal/v1/events` 按 `eventId` 去重并把结果写入 `processed_events.outcome`；未知或业务无效事件返回 202 并记录，后端暂时不可用返回 503 供 outbox 重试。动作生成前与送达前都调用 `ProactivePolicy`；送达前重新读取价格、库存、购物车或订单。顾客规则为 `ABANDONED_CART`、`BROWSE_FOLLOW_UP`、`PRICE_DROP`、`BACK_IN_STOCK`；商家规则 `LOW_STOCK`、`SALES_ANOMALY` 位于 `agents/merchant/proactive.py`，通过 `register_evaluator`/`register_content_builder` 接入，T-12 引擎不硬编码商家规则。订单、加购、退订、静默、频控、过期或事实陈旧会抑制动作并保留原因。`promotion.activated` 不群发；可选每日经营摘要未实现。
- **主动动作 API**：`GET /agent/v1/proactive-actions` 只返回当前主体 `DELIVERED` 且未过期的动作；`POST .../ack|dismiss` 幂等并返回 `status`，越权访问返回 404。
- **调度**：`AGENT_SCHEDULER_ENABLED` 默认开启，进程内每 `AGENT_SCHEDULER_INTERVAL_SECONDS`（默认 30 秒）扫描到期动作、每 `AGENT_MERCHANT_SCAN_INTERVAL_SECONDS`（默认 300 秒）运行商家评估器。首版是单实例轮询：`dedupe_key` 唯一约束保证动作不重复创建，但每个实例仍会扫描，多实例部署前需迁移到共享队列或数据库锁。

### 安全护栏与主动触达策略（T-14）

- `core/guardrails/` 提供跨 Agent 复用的确定性护栏：`fencing.py`（不可信内容清洗与固定 fence 隔离）、`tools.py`（代码白名单工具授权与递归主体参数拒绝）、`schema.py`（工具参数/输出 Pydantic schema 校验）、`display.py`（UI block 信封、URL 白名单和展示载荷校验）、`events.py`（SSE 事件与序列校验）、`grounding.py`（价格/库存等后端事实落地校验）和 `memory.py`（记忆写入安全基线）。
- `core/policies.py` 提供 `ProactivePolicy` 策略原语：同意、退订、渠道、按主体时区的静默时段、频控、去重、动作过期和事实新鲜度；`evaluate` 按固定顺序返回带 `policy_version` 的结构化拒绝原因。默认策略为 `v1`、站内 `in_app`、本地时区 22:00–08:00 静默、24 小时内最多 3 次、事实最大年龄 24 小时，均可配置。
- 日志脱敏由 `core/logging.py` 统一提供：`redact_secrets`、`redact_contact_info`、`redact_log_text` 和 `redact_log_payload`；结构化日志只输出白名单字段，不打印原始 prompt、工具原始参数、令牌或联系方式。
- T-14 提供共享组件和评测基线；会话运行时、动作持久化、记忆抽取与 Agent 已由 T-10–T-13 接入。详细接口、拒绝码与接入清单见 [`docs/safety.md`](../docs/safety.md)。

### 离线评测（T-14）

在 `ai-agent/` 下运行（不调用真实 LLM、不访问网络、不访问数据库）：

```bash
.venv/bin/python -m commerce_agent.evals
```

输出逐场景 `PASS/FAIL` 与 `N/M scenarios passed`，全部通过退出码为 `0`，任一失败为 `1`。当前 7 个基线场景覆盖提示注入、主体越权、审批绕过、记忆污染、虚构价格/库存、外部展示 URL 和合法 happy path。T-10–T-13 的运行时行为由 pytest 覆盖，`evals` 暂未追加录制模型场景；场景契约与接入职责见 [`docs/safety.md`](../docs/safety.md) 第 4、6 节。

## 包结构

```text
src/commerce_agent/
├── main.py                 FastAPI 工厂与 lifespan
├── api/
│   ├── dependencies.py     主体、内部令牌与共享资源依赖
│   ├── errors.py           RFC 9457 错误映射
│   ├── middleware.py       请求 ID、结构化访问日志与兜底 500
│   ├── router.py           /agent/v1、/internal/v1 装配点
│   ├── serializers.py      camelCase 响应序列化
│   └── routes/             会话/SSE、记忆、主动动作、内部事件与健康检查
├── core/
│   ├── config.py           环境变量配置
│   ├── logging.py          JSON 日志与脱敏
│   ├── policies.py         主动触达策略原语
│   ├── guardrails/         不可信内容/工具/schema/展示/SSE/落地/记忆护栏
│   └── llm/                通用模型适配层
├── db/                     SQLAlchemy 引擎、声明式基类与 5 表 ORM 模型
├── clients/                Spring Boot 内部 API 客户端（令牌/主体头、读写重试与错误映射）
├── services/               会话存储/运行时、工具授权与注册、提示词、展示补全与分页
├── schemas/                请求、UI payload 与事件信封 schema
├── agents/                 导购/商家 Agent、工具、技能与注册；商家主动规则在 merchant/proactive.py
├── memory/                 白名单事实抽取、存储、服务与 API 数据
├── proactive/              事件入口、评估调度、策略使用、动作存储与 API
└── evals/                  离线评测框架、录制模型与安全场景
```

## 配置

配置从环境变量读取；本地开发可从项目根目录示例生成 `ai-agent/.env`：

```bash
cp ../.env.example .env
```

至少填写 `LLM_API_KEY`（示例中已给出模型和华北 2（北京）端点）；密钥只放在本地 `.env` 或环境变量中，不提交到版本库。AI 服务只自动加载当前工作目录（项目约定为 `ai-agent/`）下的 `.env`，显式环境变量优先级更高。

| 变量 | 必填 | 默认值 | 说明 |
|---|---|---|---|
| `AGENT_ENV` | 否 | `local` | `local`、`staging` 或 `production`；只有 `local` 接受 demo 主体头 |
| `AGENT_DATABASE_URL` | 是 | — | 必须使用 `postgresql+psycopg://`，包含数据库名 |
| `AGENT_TEST_DATABASE_URL` | 否（仅真实 PostgreSQL 测试） | — | 独立 `agent_test` 测试库连接；未设置时迁移/约束测试自动跳过 |
| `BACKEND_INTERNAL_URL` | 否 | `http://localhost:8080` | AI → Spring Boot 内部 API 的基地址 |
| `FRONTEND_BASE_URL` | 否 | `http://localhost:5173` | 允许的展示/结账 URL origin 与结账交接基准 |
| `INTERNAL_BACKEND_TOKEN` | 是 | — | AI → Spring Boot 内部调用令牌 |
| `INTERNAL_AGENT_TOKEN` | 是 | — | Spring Boot → AI 的 `X-Internal-Token` 校验令牌 |
| `LLM_PROVIDER` | 否 | `anthropic` | 已注册的 provider；当前为 `anthropic`（Anthropic Messages 协议） |
| `LLM_MODEL` | 是 | — | 模型 ID，示例为 `deepseek-v4.1-flash-1214` |
| `LLM_API_KEY` | 是 | — | 模型平台 API Key，禁止写入代码或提交 |
| `LLM_BASE_URL` | 是 | — | Anthropic 兼容端点，示例见 `.env.example` |
| `LLM_THINKING` | 否 | — | 思考模式：`enabled`、`disabled` 或 `adaptive`；留空则不在请求中携带 `thinking`（DeepSeek 官方端点此时默认启用 thinking） |
| `LLM_EFFORT` | 否 | — | 推理强度：`none`、`minimal`、`low`、`medium`、`high`、`xhigh`、`ultra` 或 `max`；留空则不携带 `output_config.effort` |
| `LLM_TEMPERATURE` | 否 | `0.2` | 范围 `[0, 2)`；部分供应商在思考模式下会忽略该参数 |
| `LLM_TIMEOUT_SECONDS` | 否 | `60` | 单次模型请求超时 |
| `LLM_MAX_TOKENS` | 否 | `8192` | 单次模型输出上限（含供应商定义的思考 token）；思考型模型需要留足额度，否则可能在生成可见回答前被截断 |
| `LLM_MAX_RETRIES` | 否 | `2` | 模型 SDK 的网络/5xx 重试次数，范围 0–10 |
| `LLM_FALLBACK_PROVIDER` | 否 | — | 备用模型 provider；与 `MODEL`、`API_KEY`、`BASE_URL` 同时配置或同时留空 |
| `LLM_FALLBACK_MODEL` | 否 | — | 备用模型 ID |
| `LLM_FALLBACK_API_KEY` | 否 | — | 备用模型 API Key，禁止写入代码或提交 |
| `LLM_FALLBACK_BASE_URL` | 否 | — | 备用模型 Anthropic 兼容端点 |

启动时会校验必填项、数据库协议、provider 是否已注册以及密钥配置；缺失或非法时直接失败。两个内部令牌必须不同。

### 运行时与主动策略配置（可选）

| 变量 | 默认值 | 说明 |
|---|---|---|
| `AGENT_TOOL_TIMEOUT_SECONDS` | `15` | 单次工具调用超时 |
| `AGENT_TOOL_RETRY_ATTEMPTS` | `1` | 读工具与幂等 create 工具的重试次数；其他写工具不重试 |
| `AGENT_TURN_TIMEOUT_SECONDS` | `120` | 单个模型回合的超时 |
| `AGENT_MAX_TOOL_ITERATIONS` | `10` | 模型-工具循环上限（配置允许 1–16） |
| `AGENT_HISTORY_LIMIT` | `20` | 注入模型的历史消息条数 |
| `AGENT_MEMORY_ENABLED` | `true` | 是否在回合后做记忆抽取与上下文注入 |
| `AGENT_SCHEDULER_ENABLED` | `true` | 是否运行进程内主动调度；单实例限制见下文 |
| `AGENT_SCHEDULER_INTERVAL_SECONDS` | `30` | 到期主动动作扫描间隔 |
| `AGENT_MERCHANT_SCAN_INTERVAL_SECONDS` | `300` | 商家规则评估间隔 |
| `PROACTIVE_POLICY_VERSION` | `v1` | 策略版本，写入决策与动作 |
| `PROACTIVE_QUIET_HOURS_START` / `PROACTIVE_QUIET_HOURS_END` | `22:00` / `08:00` | 按主体时区的静默时段；两者需同时设置，起止相同（如都设为 `00:00`）视为关闭 |
| `PROACTIVE_FREQUENCY_WINDOW_HOURS` / `PROACTIVE_FREQUENCY_LIMIT` | `24` / `3` | 客户/商家动作在窗口内的频控上限 |
| `PROACTIVE_MAX_FACT_AGE_HOURS` | `24` | 事实新鲜度上限 |
| `PROACTIVE_ABANDONED_CART_DELAY_MINUTES` | `30` | 弃购提醒延迟 |
| `PROACTIVE_BROWSE_FOLLOWUP_DELAY_MINUTES` | `30` | 浏览后跟进延迟 |
| `PROACTIVE_INTEREST_LOOKBACK_DAYS` | `14` | 近期兴趣回看天数 |
| `PROACTIVE_CUSTOMER_ACTION_TTL_HOURS` / `PROACTIVE_MERCHANT_ACTION_TTL_HOURS` | `168` / `48` | 动作有效期 |
| `PROACTIVE_MERCHANT_NOTIFICATIONS_ENABLED` | `true` | 商家站内提醒开关（不复用客户营销同意） |
| `PROACTIVE_MERCHANT_ANOMALY_WINDOW_DAYS` | `7` | 销售异常对比窗口 |
| `PROACTIVE_MERCHANT_MIN_ORDER_COUNT` | `3` | 对比窗口两期各自的最小订单数 |
| `PROACTIVE_MERCHANT_ANOMALY_DIRECTION` | `drop` | `drop` 或 `rise` |
| `PROACTIVE_MERCHANT_ANOMALY_THRESHOLD_PERCENT` | `30` | 触发销售异常的百分比阈值 |

更改配置后需重启服务。策略默认值、拒绝原因与适用范围见 [`docs/safety.md`](../docs/safety.md) 第 3 节。

## 安装

```bash
cd ai-agent
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.lock
python -m pip install --no-deps -e .
```

`requirements.lock` 包含运行与开发依赖，由已验证的 Python 3.12 环境生成；更新依赖后重新生成并在干净虚拟环境中验证。若系统缺少 `ensurepip`（例如 Debian/Ubuntu 未安装 `python3.12-venv`），可使用装有 pip 的 Python 引导：

```bash
python3 -m venv --without-pip .venv
python3 -m pip --python .venv/bin/python install -r requirements.lock
python3 -m pip --python .venv/bin/python install --no-deps -e .
```

## 运行与健康检查

先准备环境变量；若沿用项目根目录的 `.env`，从 `ai-agent/` 运行时可先执行 `set -a; . ../.env; set +a`。本机真实模式联调还需要同时运行 Spring Boot（8080）与前端（5173/5174），启动方式分别见 [`backend/README.md`](../backend/README.md) 与 [`frontend/README.md`](../frontend/README.md)；Vite 开发服务器已把 `/agent/*` 代理到 8000。

```bash
set -a; . ../.env; set +a   # 可选：使用根目录 .env 时
.venv/bin/uvicorn commerce_agent.main:create_app --factory --host 127.0.0.1 --port 8000 --no-access-log
curl -sS http://127.0.0.1:8000/healthz
curl -sS -i http://127.0.0.1:8000/readyz
```

`/healthz` 示例响应为 `{"status":"ok"}`；数据库可用时 `/readyz` 返回 `{"status":"ready"}`，不可用时返回 503 problem JSON。可选的手动模型连通性检查会发起真实计费请求，不属于 CI：

```bash
python scripts/smoke_llm.py
```

## 数据库与迁移

在 `ai-agent/` 下执行；Alembic 只读取数据库连接配置（`AGENT_DATABASE_URL`）：

```bash
alembic current
alembic upgrade head
```

没有 `agent` 数据库时可在不连接数据库的情况下检查迁移脚本：

```bash
alembic upgrade head --sql
```

当前 head 为 `0002_agent_core_tables`：`0001_baseline` 为空基线，`0002` 创建 5 张表。字段与约束见 [`docs/domain-model.md`](../docs/domain-model.md)；演示数据由 [`database/seeds/load_demo_data.py`](../database/seeds/load_demo_data.py) 加载，见 [`database/README.md`](../database/README.md)。迁移一旦应用，只能追加，不得改写。

真实 PostgreSQL 迁移/约束测试（T-05）需要独立的 `agent_test` 数据库；测试在随机隔离 schema 中执行两次 `alembic upgrade head` 并验证 5 张表、JSONB 类型、部分唯一索引、主体绑定、去重键和事件主键，结束时只删除该随机 schema，不读取或修改 `agent` 业务库：

```bash
# 一次性创建测试库（不要删除已有库）
psql -h <host> -p 5432 -U <admin-user> -d postgres -c "CREATE DATABASE agent_test;"

cd ai-agent
AGENT_TEST_DATABASE_URL='postgresql+psycopg://<user>:<url-encoded-password>@<host>:5432/agent_test' \
  .venv/bin/pytest tests/test_agent_schema_postgres.py
```

未设置 `AGENT_TEST_DATABASE_URL` 时，`tests/test_agent_schema_postgres.py` 的 3 个测试自动 skipped；默认测试仍不依赖 PostgreSQL。测试库准备与命令细节见 [`database/README.md`](../database/README.md)。

## 测试与质量检查

```bash
.venv/bin/pytest
.venv/bin/ruff check .
.venv/bin/ruff format --check .
.venv/bin/python -m commerce_agent.evals
```

运行 pytest 前不要把运行用的 `.env` 导出到当前 shell：`tests/test_config.py` 会断言缺少必填配置时启动失败，真实 LLM smoke 才需要这些运行变量。

测试使用 LangChain fake model、fake 后端/时钟/存储、依赖替身和录制模型，不调用真实 LLM、不访问网络、默认不依赖预先存在的 PostgreSQL。真实模型只用于手动冒烟与后续评测扩展；真实 PostgreSQL 迁移/约束验证使用 `AGENT_TEST_DATABASE_URL` 运行，不使用 SQLite/内存库替代。

`tests/test_db_models.py` 覆盖 5 张表、主体类型 CHECK、会话主体绑定、部分唯一索引、主动动作排期索引和“不单建 agent_runs/tool_calls”的元数据检查；`tests/test_agent_schema_postgres.py` 在真实 PostgreSQL 上覆盖迁移幂等、表/约束/级联；T-14 的护栏、策略与评测测试覆盖 fencing、工具主体越权、schema、展示/URL、SSE、事实落地、记忆护栏、日志脱敏、策略边界/时区和离线评测退出码。

T-10–T-13 的测试文件：`tests/test_backend_client.py`（内部 API 客户端/重试/错误映射）、`tests/test_agent_runtime.py`（fake-model 工具循环、SSE、持久化、记忆注入、商家经营/变更状态与版本冲突）、`tests/test_agent_routes.py`（会话归属、流式响应、重复消息、记忆与动作 API、内部事件）、`tests/test_memory.py`、`tests/test_proactive_engine.py` 和 `tests/test_presentation.py`。真实模式联调（2026-12-23）在本机使用真实 Spring Boot、真实 LLM 与无头浏览器完成，覆盖导购/商家对话与 SSE、购物车/结账/订单、经营摘要、记忆、主动动作，以及真实 LLM 创建变更后经人工审批接口拒绝；真实 LLM 冒烟不属于 CI。

## 与文档的关系

- [`docs/architecture.md`](../docs/architecture.md)
- [`docs/conventions.md`](../docs/conventions.md)
- [`docs/domain-model.md`](../docs/domain-model.md)
- [`docs/api-and-events.md`](../docs/api-and-events.md)
- [`docs/safety.md`](../docs/safety.md)
- [`docs/reference-mapping.md`](../docs/reference-mapping.md)

参考项目 `参考项目-commerce-agents/` 仅作为只读设计参考，不修改、不参与构建。

## 已知限制与后续衔接

- 真实认证未实现：AI 服务只在 `local` 接受 demo 主体头，且只解析请求头，不校验主体是否存在于业务库；主体存在性与角色匹配由 Spring Boot 内部 API 校验。非 local 环境拒绝未认证请求，生产认证前不得公网部署。
- 主动调度是单进程轮询，每个实例都会扫描；多实例部署前需迁移到共享队列或数据库锁。动作创建依赖 `dedupe_key` 唯一约束去重。
- 主动提醒只做站内送达，文案当前为确定性模板（不是模型生成）；可选每日经营摘要未实现；`promotion.activated` 不群发。
- 被抑制的动作同样参与 `dedupe_key` 唯一去重；若某天首次评估恰好处于静默时段，静默结束后当前不会自动补发同一去重键的动作，次日的周期评估会生成新键。需要“静默后补发”的部署需调整去重键或调度策略。
- 记忆白名单仅 `budget_max_minor`/`preferred_category`；抽取为确定性规则而非模型抽取；当前不设置过期时间、没有自动清理；删除为软删除。
- 模型-工具循环默认上限为 10（可配置到 16）；复杂流程到达上限会返回 `TOOL_LOOP_LIMIT`，不会伪造完成。
- 思考型模型的思考 token 计入 `LLM_MAX_TOKENS`（默认 8192）；若模型在生成可见回答前被截断，回合返回 `LLM_RESPONSE_TRUNCATED` 且不保存空 assistant 消息；只有 thinking 或空内容时返回 `LLM_EMPTY_RESPONSE`。保留部分可见回答时 `finishReason=length`。
- `evals` 仍为 T-14 的 7 个基线场景；T-10–T-13 的运行时行为由 pytest 覆盖，完整录制模型场景与 CI 留待 T-17。
- 容器/Compose、CI 与可重复演示脚本尚未完成；本机真实模式联调依赖已有数据库种子、运行中的 Spring Boot 与真实 LLM 凭证，T-17 需在干净环境验证。
- T-05 真实 PostgreSQL 测试需要独立 `agent_test` 与 `AGENT_TEST_DATABASE_URL`；未配置时 3 个测试跳过。
- 当前仅注册 `anthropic` 协议适配器；切换其他协议需新增适配器。
