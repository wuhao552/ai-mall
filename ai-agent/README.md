# ai-agent

FastAPI + LangChain 的 Agent 服务，Python 包 `commerce_agent`，源码位于 `src/commerce_agent/`。它拥有 `agent` 数据库，未来负责导购与商家 Agent、会话运行时、记忆、主动引擎和离线评测。

> 当前状态：已实现通用 AI 模块（供应商无关的 LangChain 模型适配层）、AI 服务基础运行时（配置、结构化日志、统一错误、健康检查、local 开发态主体与内部令牌依赖），以及 `agent` 库的 5 张核心表、SQLAlchemy ORM 模型和 Alembic 迁移。会话/SSE、导购与商家 Agent、工具、记忆和主动引擎的业务实现尚未完成；`/agent/v1` 与 `/internal/v1` 仅保留装配点和鉴权依赖。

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

当前默认示例使用千问AI平台的 Anthropic 兼容端点，模型为 `deepseek-v4.1-flash-1214`。该平台 API Key 按地域创建，示例地址对应华北 2（北京）；其他地域需同时替换 `LLM_BASE_URL` 和同地域的 Key。参考：[Anthropic Messages API](https://platform.qianwenai.com/docs/api-reference/chat/anthropic)、[DeepSeek 模型接入](https://platform.qianwenai.com/docs/developer-guides/third-party-models/deepseek)。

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
- `/agent/v1/**` 与 `/internal/v1/**` 当前没有任何业务路由，未实现路径返回真实的 404 problem 响应，不伪造成功。

## 包结构

```text
src/commerce_agent/
├── main.py                 FastAPI 工厂与 lifespan
├── api/
│   ├── dependencies.py     主体、内部令牌与共享资源依赖
│   ├── errors.py           RFC 9457 错误映射
│   ├── middleware.py       请求 ID、结构化访问日志与兜底 500
│   ├── router.py           /agent/v1、/internal/v1 装配点
│   └── routes/health.py    健康检查
├── core/
│   ├── config.py           环境变量配置
│   ├── logging.py          JSON 日志与脱敏
│   └── llm/                通用模型适配层
├── db/                     SQLAlchemy 引擎、声明式基类与 5 表 ORM 模型
├── clients/                待实现的 Spring Boot 内部 API 客户端
├── services/               待实现的会话运行时
├── schemas/                待实现的 Pydantic schema
├── agents/                 待实现的导购/商家 Agent（skills/*/SKILL.md）
├── memory/                 待实现的记忆
├── proactive/              待实现的主动引擎
└── evals/                  待实现的评测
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
| `INTERNAL_BACKEND_TOKEN` | 是 | — | AI → Spring Boot 内部调用令牌；客户端尚未实现，当前仅校验配置 |
| `INTERNAL_AGENT_TOKEN` | 是 | — | Spring Boot → AI 的 `X-Internal-Token` 校验令牌 |
| `LLM_PROVIDER` | 否 | `anthropic` | 已注册的 provider；当前为 `anthropic`（Anthropic Messages 协议） |
| `LLM_MODEL` | 是 | — | 模型 ID，示例为 `deepseek-v4.1-flash-1214` |
| `LLM_API_KEY` | 是 | — | 模型平台 API Key，禁止写入代码或提交 |
| `LLM_BASE_URL` | 是 | — | Anthropic 兼容端点，示例见 `.env.example` |
| `LLM_TEMPERATURE` | 否 | `0.2` | 范围 `[0, 2)`；部分供应商在思考模式下会忽略该参数 |
| `LLM_TIMEOUT_SECONDS` | 否 | `60` | 单次模型请求超时 |
| `LLM_MAX_TOKENS` | 否 | `2048` | 单次模型输出上限（含供应商定义的思考 token） |
| `LLM_MAX_RETRIES` | 否 | `2` | 模型 SDK 的网络/5xx 重试次数，范围 0–10 |

启动时会校验必填项、数据库协议、provider 是否已注册以及密钥配置；缺失或非法时直接失败。两个内部令牌必须不同。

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

```bash
uvicorn commerce_agent.main:create_app --factory --host 127.0.0.1 --port 8000 --no-access-log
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

## 测试与质量检查

```bash
pytest
ruff check .
ruff format --check .
```

测试使用 LangChain fake model、依赖替身和 fake 数据库，不调用真实 LLM、不访问网络、不依赖预先存在的 PostgreSQL。真实模型只用于手动冒烟与后续离线评测；数据库迁移与真实就绪检查应在具备 PostgreSQL 的环境中验证。

`tests/test_db_models.py` 覆盖 5 张表、主体类型 CHECK、会话主体绑定、部分唯一索引、主动动作排期索引和“不单建 agent_runs/tool_calls”的元数据检查。需要数据库的迁移/约束验证必须连接真实 PostgreSQL，不能用 SQLite 或内存库替代。

## 与文档的关系

- [`docs/architecture.md`](../docs/architecture.md)
- [`docs/conventions.md`](../docs/conventions.md)
- [`docs/domain-model.md`](../docs/domain-model.md)
- [`docs/api-and-events.md`](../docs/api-and-events.md)
- [`docs/reference-mapping.md`](../docs/reference-mapping.md)

参考项目 `参考项目-commerce-agents/` 仅作为只读设计参考，不修改、不参与构建。

## 已知限制与后续衔接

- `agent` 库表已建立，但会话/消息/SSE、Agent 提示词与技能、工具、记忆和主动引擎的运行逻辑尚未实现，属于 T-10 及之后任务。
- local 身份目前只解析请求头，不校验主体是否存在于 `customers` / `merchants` 表；主体存在性与角色校验由 T-07 补齐。
- 当前仅注册 `anthropic` 协议适配器；切换其他协议需新增适配器。
- 非 local 环境没有正式认证实现，受保护请求一律被拒绝，生产认证前不得公网部署。
- `INTERNAL_BACKEND_TOKEN` 仅完成配置校验；AI → Spring Boot 客户端实现后再使用。
