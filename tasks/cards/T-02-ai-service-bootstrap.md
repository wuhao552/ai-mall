---
id: T-02
title: AI 服务工程初始化
workstream: ai
suggested_owner: ai-agent
owner: ai-agent
status: review
depends_on: []
integrates_with: []
---

# T-02 AI 服务工程初始化

## 目标

在 `ai-agent/` 建立可运行、可测试的 FastAPI + LangChain 服务基础，固定 Python 包布局、配置、数据库连接、日志、身份依赖、内部令牌校验和 Alembic 基线。

## 范围

- Python 3.12、`pyproject.toml`、虚拟环境与依赖锁定方式（在 README 中固定并提交 lock 文件或等价可复现产物）。
- `src/commerce_agent/` 包布局；`app` 工厂或明确的 ASGI 入口；uvicorn 启动命令。
- 依赖：FastAPI、LangChain、Pydantic v2、pydantic-settings、SQLAlchemy 2 异步、PostgreSQL 驱动、Alembic、httpx、pytest、ruff 及测试辅助依赖。不要在本任务实现业务表或 Agent。
- 配置从环境变量读取；校验必填项并在启动时给出清晰错误。
- `/healthz`（不依赖外部服务）与 `/readyz`（检查 `agent` 数据库）路由。
- 统一错误响应和请求 ID/结构化日志基础；与 Spring Boot 的错误格式语义一致。
- 异步数据库引擎/会话依赖、Alembic 配置和 `db/` 目录接线；T-05 将在此添加模型和迁移。
- 身份与鉴权依赖：local-only demo 主体头解析、服务间 `X-Internal-Token` 校验；非 local 环境不信任 demo 头。
- 预留 `/agent/v1` 和 `/internal/v1` 路由装配点，但不要伪造不存在的会话/事件接口；未实现路径应返回真实的 404/未实现错误。
- LLM 供应商配置结构（供应商、模型、base URL、密钥、超时、温度）不接入真实调用；记录 T-10 如何扩展 provider 适配。
- 更新 `ai-agent/README.md`：安装/测试/启动/Alembic 命令、环境变量和已知限制。

## 不包含

- `agent` 库的表和 ORM 模型（T-05）。
- 会话、SSE、LangChain Agent、工具、记忆、主动引擎（T-10 及之后）。
- 前端、Spring Boot 业务 API、外部消息通道。
- 真实模型供应商调用与评测数据集。

## 交付物

- `pyproject.toml`、锁文件/安装说明、`.venv` 创建说明、Ruff/pytest 配置。
- `ai-agent/src/commerce_agent/` 基础包、FastAPI 入口、设置、数据库/Alembic 接线、安全依赖、健康路由和测试。
- 更新后的 `ai-agent/README.md`。

## 验收标准

- [x] 按 README 的命令创建虚拟环境并安装；测试命令和 Ruff 检查通过，不依赖真实 LLM、网络或预先存在的数据库。
- [x] 按 README 启动服务；`/healthz` 返回成功；`/readyz` 在数据库不可用时返回非 200，可用时返回 200（测试可使用依赖替身）。
- [x] `alembic current` 与基线迁移命令在空的 `agent` 数据库上可执行；不包含业务表（由 T-05 添加）。
- [x] 单元测试覆盖 demo 身份依赖、内部令牌依赖、非法/缺失配置；非 local 环境不接受 demo 头。
- [x] 仓库没有真实密钥、模型密钥或生成的数据库数据；参考项目未被修改。
- [x] README 写明的启动命令在干净环境中可复现。

## 依赖与协作

- 无开工依赖。
- 下游：T-05、T-10、T-11、T-12、T-13、T-14 直接使用本工程。
- 与 T-01 对齐统一错误码、开发态身份头和内部令牌含义（令牌值可以不同）；不要各自发明不一致的约定。

## 参考

- [`docs/architecture.md`](../../docs/architecture.md)
- [`docs/conventions.md`](../../docs/conventions.md)
- [`docs/api-and-events.md`](../../docs/api-and-events.md) 第 1 节
- 参考项目 `commerce-common/` 的配置与入口组织（只读参考，不照搬运行时）
