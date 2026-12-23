# database

本项目使用一个 PostgreSQL 实例（PostgreSQL 16+），其中有两个归属不同的数据库：

| 数据库 | 归属 | 迁移 | 内容 |
|---|---|---|---|
| `commerce` | Spring Boot | Flyway，[`V1__commerce_core.sql`](../backend/src/main/resources/db/migration/V1__commerce_core.sql) | 9 张表：商家、客户、商品、规格与库存、购物车条目、订单、事件/outbox、待审批变更、营销项 |
| `agent` | AI 服务 | Alembic，[`0002_agent_core_tables.py`](../ai-agent/alembic/versions/0002_agent_core_tables.py)（前有 `0001_baseline`） | 5 张表：会话、消息、记忆、主动动作、事件去重 |

当前共 **14 张业务表**：13 张核心表 + 1 张促销/活动表；迁移工具另有元表 `flyway_schema_history`（commerce）和 `alembic_version`（agent）。完整字段、约束、图片 JSONB 规则和旧表合并对照见 [`docs/domain-model.md`](../docs/domain-model.md)。两库之间没有外键，只保存对方实体的 UUID。

## 当前状态

- 双库迁移、`agent` 的 SQLAlchemy 2 ORM 模型和 14 张表的精简数据契约已落地；`commerce` 基线已用 Flyway CLI 在 PostgreSQL 16 上验证；T-05 已补真实 PostgreSQL 的 agent 迁移/约束自动化测试。
- Spring Boot 启动时由 Flyway 校验/应用 `commerce` 迁移；T-04 已补齐真实 PostgreSQL 的迁移与约束测试（见下文“迁移与约束测试”）。
- 演示种子 [`load_demo_data.py`](seeds/load_demo_data.py) 和 17 张商品图片已提前提供（后者带来源与授权记录）。
- 已提供可直接导入的完整 SQL 快照 [`snapshots/commerce.sql`](snapshots/commerce.sql) 与 [`snapshots/agent.sql`](snapshots/agent.sql)，导入说明见 [`snapshots/README.md`](snapshots/README.md)。
- `infra/postgres/init/`、Docker Compose、演示脚本和 CI 仍由 T-17 负责；业务 API 尚未实现，所以当前种子直接写库，并通过迁移里的 CHECK/唯一约束校验数据。

## 直接导入演示快照（最快）

如果只需要一个可立即使用的演示库，可以跳过本节的迁移工具步骤：先创建两个空的 UTF8 数据库，再按 [`snapshots/README.md`](snapshots/README.md) 导入 `commerce.sql` 和 `agent.sql`。快照包含 14 张业务表、演示数据以及 Flyway/Alembic 迁移历史；导入后不需要再运行 V1/0002 或种子脚本。快照由同一份迁移和种子在 PostgreSQL 16.2 上生成，面向 PostgreSQL 16+。

如果要从源码重建，或需要验证迁移本身，继续按下面的“创建数据库 → 应用迁移 → 演示种子”执行即可，不需要导入快照。

## 创建数据库

先确认目标实例可连接、目标库是否已存在；**不要在未检查的情况下删除已有库或表**。开发演示可使用 PostgreSQL 管理员角色创建，生产环境应改为只拥有所需数据库权限的专用角色。

```bash
psql -h <host> -p 5432 -U <admin-user> -d postgres -c "CREATE DATABASE commerce;"
psql -h <host> -p 5432 -U <admin-user> -d postgres -c "CREATE DATABASE agent;"
```

密码由 psql 交互输入，或使用本地 `.pgpass`/私有环境配置；不要写进仓库、命令历史或日志。如果 PostgreSQL 运行在 Windows 宿主机而从 WSL2 连接，请使用当前可达的宿主机地址；WSL 网关地址可能随重启变化。

`infra/postgres/init/` 目前为空；容器环境下的自动建库由 T-17 补充。

## 应用迁移

### commerce（Flyway）

迁移由 Spring Boot 启动时的 Flyway 自动校验并应用（`local` profile 使用应用数据源）；需要单独验证迁移时也可以在仓库根目录使用 Flyway CLI。不要同时运行两个迁移入口。

```bash
FLYWAY_URL='jdbc:postgresql://<host>:5432/commerce' \
FLYWAY_USER='<user>' \
FLYWAY_LOCATIONS='filesystem:backend/src/main/resources/db/migration' \
flyway migrate
```

密码通过当前本地会话的 Flyway 配置或受支持的交互式/环境方式提供，不写进命令历史或仓库。首次执行会创建 `flyway_schema_history` 并应用 `V1__commerce_core.sql`；再次执行应显示没有新迁移。

不要在未建立 Flyway 历史的情况下手工把 `V1__commerce_core.sql` 应用到将来还要由 Spring Boot 管理的数据库，否则会出现“非空 schema 没有迁移历史”的冲突。迁移一旦应用到共享环境，只能追加 `V2__...` 等新迁移。

## 迁移与约束测试（backend）

默认 `./mvnw test` 不启动数据库。真实 PostgreSQL 的迁移、约束和并发测试由 `postgres-it` Maven profile 运行，使用独立测试库（如 `commerce_test`）中的随机 schema，不读取或修改 `commerce`/`agent` 业务库。

1. 准备独立测试库（只建一次；不要指向已有业务库）：

```bash
psql -h <host> -p 5432 -U <admin-user> -d postgres -c "CREATE DATABASE commerce_test;"
```

2. 在本机未入库的 `.env` 中设置以下变量（名称与根目录 `.env.example` 一致）：

```text
COMMERCE_TEST_DATABASE_URL=jdbc:postgresql://<host>:5432/commerce_test
COMMERCE_TEST_DATABASE_USERNAME=<user>
COMMERCE_TEST_DATABASE_PASSWORD=<password>
```

3. 从仓库根目录导出 `.env` 后运行：

```bash
cd backend
set -a; . ../.env; set +a
./mvnw verify -Ppostgres-it
```

- 每个集成测试在当前测试库创建一个随机 `it_<...>` schema，应用 classpath 中的 Flyway 迁移，验证重复迁移与校验、9 张业务表、索引与唯一键、默认值、唯一键/外键/CHECK、JSONB 结构、审批与营销约束、版本条件更新的并发单赢家，结束后删除该 schema。
- 需要 PostgreSQL 16+；已在 PostgreSQL 18.3 上验证。没有 Docker 也能运行；不启用该 profile 时 `./mvnw test` 仍不需要数据库。
- 集成测试由 Maven Failsafe 运行（如 `CommerceSchemaIT`、`CatalogInventoryIT`、`CustomerBehaviorOutboxIT`、`CartOrderPromotionIT`、`MerchantOperationsApprovalIT`，后续任务继续追加）；不要把它们改成 Surefire 默认测试，否则会破坏 T-01 的无数据库测试约束。每个测试类在 `commerce_test` 中创建自己的随机 schema 并在结束后删除。`CustomerBehaviorOutboxIT` 额外使用本地 stub HTTP server 验证 outbox 发布器，并需要已导出的 `INTERNAL_BACKEND_TOKEN` 与 `INTERNAL_AGENT_TOKEN`（均来自 `.env`）；`CartOrderPromotionIT` 与 `MerchantOperationsApprovalIT` 额外需要已导出的 `INTERNAL_BACKEND_TOKEN`。

### agent（Alembic）

在 `ai-agent/` 下执行；`AGENT_DATABASE_URL` 必须使用 `postgresql+psycopg://`，密码需 URL 编码。本地建议写在未入库的 `ai-agent/.env` 中，不要把真实密码放进仓库或命令历史。

```bash
cd ai-agent
# 在本地 .env 中设置 AGENT_DATABASE_URL，例如：
# postgresql+psycopg://<user>:<url-encoded-password>@<host>:5432/agent
.venv/bin/alembic upgrade head
.venv/bin/alembic current
```

当前 head 为 `0002_agent_core_tables`。`0001_baseline` 是空基线，`0002` 创建 5 张表、检查约束和索引；再次 `upgrade head` 不会重复执行。

### agent 迁移/约束测试（T-05）

默认 `pytest` 不依赖 PostgreSQL；设置 `AGENT_TEST_DATABASE_URL` 后启用 `tests/test_agent_schema_postgres.py`。测试只连接独立测试库，在库内创建随机 `agent_it_<...>` schema，执行真实 `alembic upgrade head`（重复执行验证幂等）并检查 5 张表、主体绑定、JSONB 类型、部分唯一索引、去重键和事件主键，结束后只删除该随机 schema；不要指向 `agent` 业务库。

1. 准备独立测试库（只建一次，不要在未检查的情况下删除已有库）：

```bash
psql -h <host> -p 5432 -U <admin-user> -d postgres -c "CREATE DATABASE agent_test;"
```

2. 设置测试连接（名称与根目录 `.env.example` 一致）：

```text
AGENT_TEST_DATABASE_URL=postgresql+psycopg://<user>:<url-encoded-password>@<host>:5432/agent_test
```

3. 在 `ai-agent/` 下运行：

```bash
cd ai-agent
AGENT_TEST_DATABASE_URL='postgresql+psycopg://<user>:<url-encoded-password>@<host>:5432/agent_test' \
  .venv/bin/pytest
```

- 明文测试连接只放在本地环境或 `.env`，不写入仓库、日志或提交记录。
- 未设置变量时这 3 个真实 PostgreSQL 测试会显示为 skipped，其余默认测试仍可离线运行。

## 演示种子

种子脚本读取 `commerce` 和 `agent` 目标库，先校验表已由迁移建立，再使用固定 UUID 和 `ON CONFLICT DO NOTHING` 写入；重复运行只会得到 `+0`。

```bash
ai-agent/.venv/bin/python database/seeds/load_demo_data.py \
  --host <host> --port 5432 --user <user> \
  --commerce-db commerce --agent-db agent
```

- 未设置 `PGPASSWORD` 时脚本会交互询问密码；也可以在当前本地会话设置，切勿写入仓库。
- 需使用已安装项目依赖的 Python（示例为 `ai-agent/.venv`），才能导入 `psycopg`。
- 当前种子包含（均为虚构）：
  - `commerce`：1 个商家、2 个客户（其中一个未同意主动触达）、17 个商品、22 个规格、1 条购物车条目、3 个订单、6 条事件、2 条待审批/历史变更、1 个促销和 1 个活动；
  - `agent`：2 个会话、8 条消息、2 条记忆、3 条主动动作（其中 1 条因未同意被抑制）、6 条事件消费记录。
- 固定 demo 主体：客户 `00000000-0000-0000-0000-000000000001`，商家 `00000000-0000-0000-0000-000000000002`。其余固定 ID 在脚本中集中定义。
- 种子直接写库的原因是业务 API 尚未实现；T-17 接入完整服务后，联调路径仍应优先走业务 API。种子数据只使用迁移已定义的字段和约束，不改变 DDL。

示例验收可以检查预置的运营场景（种子加载后）：

- 已同意客户的购物车里有咖啡机，且存在降价事件和一条 `DELIVERED` 的降价主动动作；
- 未同意客户存在一条 `SUPPRESSED`、原因为 `CONSENT_MISSING` 的降价动作；
- 商家有一条 `PENDING` 的补货变更，目标咖啡机规格的 `base_version` 与当前 `version` 一致；
- 咖啡机、摄像头、部分台灯/狗床库存处于低库存或零库存状态。

## 商品图片

- 图片文件位于 [`frontend/apps/storefront/public/media/products/`](../frontend/apps/storefront/public/media/products)，共 17 张；来源、作者、许可与演示商品对应关系见 [`IMAGE-CREDITS.md`](../frontend/apps/storefront/public/media/products/IMAGE-CREDITS.md)。
- 素材为 CC0 1.0 或公有领域；种子商品使用虚构品牌和名称，不依赖外网图片。
- 数据库不存图片二进制，也不建图片表；`products.images` 只保存 `key`、`alt`、`width`、`height` 的有序 JSONB 数组，第一项为主图。后端按 key 输出 `/media/products/...` URL。
- 当前演示直接由前端静态目录提供这些文件；商家上传和对象存储属于后续扩展，届时保持 `key` 形状不变。

## 迁移规则

- 迁移一旦被应用，不修改历史，只追加新迁移。
- `snapshots/` 中的 SQL 是迁移与种子生成的派生产物，不替代迁移；schema 或演示数据变更后需要重新生成并复核快照。
- 数据库测试使用真实 PostgreSQL；关键唯一键、外键、CHECK 和并发行为不能用内存数据库替代。
- 不要由应用自动建表；迁移工具是唯一 DDL 来源。
- 不在数据库脚本或种子中写真实密钥/令牌。
