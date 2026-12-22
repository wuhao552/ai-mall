# database

本项目使用一个 PostgreSQL 实例（本地默认 5432），其中有两个归属不同的数据库：

| 数据库 | 归属 | 迁移 | 内容 |
|---|---|---|---|
| `commerce` | Spring Boot | Flyway，`backend/src/main/resources/db/migration/` | 商品、库存、客户、同意、购物车、订单、促销、活动、行为事件、outbox、待审批变更、审计 |
| `agent` | AI 服务 | Alembic，`ai-agent/alembic/versions/` | 会话、消息、Agent 运行、工具调用、记忆、主动动作、已处理事件 |

详细表结构、约束和不变量见 [`docs/domain-model.md`](../docs/domain-model.md)。两库之间没有外键，只保存业务实体的 UUID。

## 创建本地数据库

本地示例配置使用同一个数据库角色（见 `.env.example` 的 `POSTGRES_USER`、`POSTGRES_PASSWORD`），拥有 `commerce` 与 `agent` 两个数据库。可使用 `createdb`/`CREATE DATABASE` 或本地数据库管理工具创建，并确保角色有权限。

T-17 将提供 `infra/postgres/init/` 初始化脚本、容器 Compose 与 README，使两个库能在新环境中自动创建。`infra/postgres/init/` 当前为空。

当前工作环境只检测到 PostgreSQL 客户端，默认 5432 上没有运行服务；开始执行 T-04/T-05 的数据库验收前需要启动本地 PostgreSQL 或准备 Docker。

## 种子数据

`database/seeds/` 保存 T-17 的确定性演示种子与加载说明，不参与 Flyway/Alembic 迁移。约定固定 demo 主体：

- 客户：`00000000-0000-0000-0000-000000000001`
- 商家：`00000000-0000-0000-0000-000000000002`

种子仅使用虚构商家/品牌/商品和本地占位图片，不使用真实个人数据或未授权图片。

## 迁移规则

- 迁移一旦被应用，不修改历史，只追加新迁移。
- 数据库测试使用真实 PostgreSQL；关键唯一键、外键、CHECK 和并发行为不能用内存数据库替代。
- 不要由应用自动建表；迁移工具是唯一 DDL 来源。
- 不在数据库脚本或种子中写真实密钥/令牌。
