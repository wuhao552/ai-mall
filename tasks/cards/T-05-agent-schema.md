---
id: T-05
title: agent 数据库模型与迁移
workstream: ai
suggested_owner: ai-agent
owner: ai-agent
status: review
depends_on: [T-02]
integrates_with: [T-10, T-11, T-12]
---

# T-05 agent 数据库模型与迁移

> 当前进展（2026-12-22）：`db/models.py`、`0002_agent_core_tables.py`、模型元数据测试以及真实 PostgreSQL 的迁移/约束自动化测试已完成（测试使用独立 `agent_test` 与随机隔离 schema，命令见 `ai-agent/README.md`）。演示种子位于 `database/seeds/`，不属于本卡迁移。

## 目标

在 `agent` 数据库建立会话、消息、记忆、主动动作和事件去重模型，为 T-10–T-13 提供持久化基础。

## 范围

- 在 `ai-agent/src/commerce_agent/db/` 定义 SQLAlchemy 2 异步 ORM 模型和到 Alembic metadata 的接线。
- 创建 Alembic 基线迁移，覆盖 [`docs/domain-model.md`](../../docs/domain-model.md) 的 `agent` 表：
  `conversations`、`messages`、`memory_facts`、`proactive_actions`、`processed_events`。
- 落实：UUID 主键、`TIMESTAMPTZ`、JSONB 字段；会话渠道与主体字段的约束；`messages.parts`/`meta` 类型约束；消息 `client_message_id` 在同会话内唯一（非空时）；主动动作 `dedupe_key` 唯一；`processed_events` 主键；同一主体 + 有效 `fact_key` 的记忆部分唯一；记忆和动作的过期/状态字段。
- 为会话查询、动作列表与排期扫描、事件去重、主体索引等添加必要索引。
- 使用 PostgreSQL 编写迁移/约束测试（容器或本地数据库均可）；验证关键唯一约束和主体绑定约束。
- 如果实现需要调整字段，同步更新 [`docs/domain-model.md`](../../docs/domain-model.md)。

## 不包含

- 会话 API、SSE、模型调用或工具执行（T-10）。
- 记忆提取、校验与删除逻辑（T-11）。
- 主动触发规则和动作服务（T-12）；商家 Agent（T-13）。
- `commerce` 库、跨库外键、演示种子数据（演示种子已按用户要求另行提供）。

## 交付物

- ORM 模型、Alembic 迁移、数据库会话/元数据接线。
- 迁移与约束测试。
- 更新后的 `ai-agent/README.md` 或数据库说明。

## 验收标准

- [x] 在空的 `agent` 数据库上执行 `alembic upgrade head` 成功；再执行不报错。
- [x] 迁移生成所有约定表、索引和约束；`alembic current` 显示当前版本。
- [x] 非法数据（例如 `shopping` 会话没有 `customer_id`、重复 `processed_events`、重复 `dedupe_key`）被数据库拒绝。
- [x] 测试不依赖外部 LLM；PostgreSQL 测试命令和替代方式写清楚。
- [x] 迁移与 ORM 没有混入业务逻辑或 API；演示数据另存于 `database/seeds/`；未修改参考项目。

## 依赖与协作

- 开工依赖 T-02。
- 下游：T-10、T-11、T-12、T-13、T-14。
- 与 T-04 各自拥有自己的数据库；业务 ID 只作为 UUID 值保存，不建跨库外键。

## 参考

- [`docs/domain-model.md`](../../docs/domain-model.md)
- [`docs/architecture.md`](../../docs/architecture.md)
- 参考项目 `commerce-common/` 的 memory/streaming/turn 模块（只读参考，不复用其存储实现）
