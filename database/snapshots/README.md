# 演示数据库 SQL 快照

本目录提供可直接导入空 PostgreSQL 数据库的演示快照：

| 文件 | 导入目标 | 内容 |
|---|---|---|
| `commerce.sql` | `commerce` | 9 张业务表、`flyway_schema_history` 和演示数据 |
| `agent.sql` | `agent` | 5 张业务表、`alembic_version` 和演示数据 |

- 快照由本项目的迁移与种子脚本生成：Flyway `V1__commerce_core.sql`、Alembic `0002_agent_core_tables`、[`load_demo_data.py`](../seeds/load_demo_data.py)。
- 生成环境为 PostgreSQL 16.2，面向项目要求的 PostgreSQL 16+；导出时使用 `pg_dump --no-owner --no-privileges`，恢复后的对象归执行导入的数据库用户所有。
- 快照包含完整 schema、演示数据和迁移历史。全部为虚构数据，不包含密码、真实个人信息或外部服务连接信息。
- 快照中的业务时间戳以生成时刻为准；种子重新加载会得到相同主体、商品和业务关系，但时间值会按运行时刻重新计算。

## 导入

先创建两个空数据库；**不要导入到已有表或已有演示数据的库**。密码由 `psql` 交互输入，不要写入仓库或命令历史。

```bash
psql -h <host> -p 5432 -U <admin-user> -d postgres -c "CREATE DATABASE commerce;"
psql -h <host> -p 5432 -U <admin-user> -d postgres -c "CREATE DATABASE agent;"

psql -h <host> -p 5432 -U <user> -d commerce -v ON_ERROR_STOP=1 \
  -f database/snapshots/commerce.sql
psql -h <host> -p 5432 -U <user> -d agent -v ON_ERROR_STOP=1 \
  -f database/snapshots/agent.sql
```

导入后：

- 不需要再执行 `V1__commerce_core.sql` 或 `alembic upgrade head`；Flyway/Alembic 历史已经随快照写入。之后新增的迁移仍可按正常流程增量执行。
- 不要再使用 `flyway baseline` 或 Alembic 重新初始化历史。
- 可以用 `flyway info` 和 `alembic current` 确认迁移历史。
- 如果更愿意从源码重建全部对象，按 [`database/README.md`](../README.md) 的“创建数据库 → 应用迁移 → 演示种子”步骤执行即可，不需要导入这些快照。

## 重新生成

在 PostgreSQL 16 环境中应用 Flyway 基线和 Alembic head，运行 [`load_demo_data.py`](../seeds/load_demo_data.py) 后，在 PostgreSQL 16 客户端下执行：

```bash
pg_dump --format=plain --no-owner --no-privileges --encoding=UTF8 \
  --dbname=<commerce-db> > database/snapshots/commerce.sql
pg_dump --format=plain --no-owner --no-privileges --encoding=UTF8 \
  --dbname=<agent-db> > database/snapshots/agent.sql
```

如果改用 PostgreSQL 17/18 的 `pg_dump` 生成，输出可能带有旧版本不支持的 GUC；向 PostgreSQL 16+ 分发时建议使用 PostgreSQL 16 的 `pg_dump`。
