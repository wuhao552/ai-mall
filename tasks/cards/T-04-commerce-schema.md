---
id: T-04
title: commerce 数据库模型与迁移
workstream: backend
suggested_owner: backend-agent
owner: backend-agent
status: review
depends_on: [T-01]
integrates_with: [T-06, T-08, T-09]
---

# T-04 commerce 数据库模型与迁移

> 当前进展（2026-12-22）：`V1__commerce_core.sql` 为前序已建立基线，T-01 已将迁移接入 Spring Boot 启动时的 Flyway；本卡补齐了基于真实 PostgreSQL 的迁移/约束测试（`./mvnw verify -Ppostgres-it`）。演示种子位于 `database/seeds/`，不属于本卡 DDL。

## 目标

用 Flyway 在 `commerce` 数据库建立完整的首版关系模型，使后端各领域任务能围绕稳定的数据契约实现。

## 范围

- 在 `backend/src/main/resources/db/migration/` 添加基线迁移，覆盖 [`docs/domain-model.md`](../../docs/domain-model.md) 第 2 节的 `commerce` 表：`merchants`、`customers`、`products`、`product_variants`、`cart_items`、`orders`、`events`、`staged_changes`、`marketing_items`。
- 落实主键、外键、唯一约束、非空约束、CHECK 约束和必要索引：
  - UUID 主键、金额 `_minor` 为整数、时间为 `TIMESTAMPTZ`；
  - SKU 唯一、同一客户+规格的购物车条目唯一、订单/事件/变更幂等键唯一；
  - 规格的 `available_qty`/`safety_stock` 非负，购物车 `quantity` 为正；
  - 商品、规格、营销项的 `version` 乐观锁字段；
  - 商品/库存/促销变更可追溯的 `staged_changes` 字段和 `expires_at`；
  - 商品图片使用 `products.images` JSONB，不建图片表或 `image_url` 列。
- 在 `database/README.md` 记录两库归属、迁移归属和本地创建/验证数据库的说明；演示种子不属于本卡 DDL，已按用户要求提前另行提供。
- 为 PostgreSQL 编写迁移/约束测试（Testcontainers 或本地 PostgreSQL 均可），验证唯一键、外键、库存非负、幂等键和并发版本字段的数据库行为。
- 如果实现不得不偏离字段模型，先更新 [`docs/domain-model.md`](../../docs/domain-model.md) 并在交付中说明原因。

## 不包含

- `agent` 库与 Alembic 迁移（T-05）。
- JPA 实体、Repository、领域服务和业务 API（后续领域任务）。
- 演示种子数据、Docker Compose、CI（T-17）；其中演示种子已按用户要求提前提供。
- 数据回滚脚本（Flyway 以向前迁移为主，不要求 undo）。

## 交付物

- Flyway 基线迁移 SQL、必要的测试。
- 数据库 README 和更新后的模型文档。
- 迁移/约束测试的运行说明。

## 验收标准

- [x] 在空的 `commerce` 数据库上运行 Flyway 迁移成功；重复启动不报错。
- [x] 所有领域表、约束和索引与文档一致；抽查或自动化测试覆盖上述关键约束。
- [x] 违反唯一键、库存为负、无效外键、重复幂等键时数据库拒绝写入；合法写入成功。
- [x] 迁移测试可在干净环境重复运行；若本机无 Docker，README 给出使用本地 PostgreSQL 的等价命令。
- [x] 迁移 SQL 没有混入演示种子、AI 表或业务逻辑（种子另行存放）；未修改参考项目。

## 依赖与协作

- 开工依赖 T-01。
- 下游：T-06、T-07、T-08、T-09 都基于本迁移；后续只能新增迁移。
- 数据模型变更需通知所有使用方；与 T-05 保持两库独立、不建立跨库外键。

## 参考

- [`docs/domain-model.md`](../../docs/domain-model.md)
- [`docs/architecture.md`](../../docs/architecture.md)
- 参考项目 `examples/demo_common/` 与 `examples/retail/data/` 的实体概念（只读参考；字段以本项目文档为准）
