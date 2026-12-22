---
id: T-01
title: Spring Boot 后端工程初始化
workstream: backend
suggested_owner: backend-agent
owner: backend-agent
status: review
depends_on: []
integrates_with: []
---

# T-01 Spring Boot 后端工程初始化

## 目标

在 `backend/` 建立一个可运行、可测试、配置外部化的 Spring Boot 模块化单体基础工程，为 T-04 及后续领域任务提供统一的技术基线和公共约定。

## 范围

- Spring Boot 4.2.x（初始化时锁定最新补丁版本）、Java 21 编译目标、Maven Wrapper；基础包 `com.proactivecommerce`。
- 依赖：Web、Validation、Spring Data JPA、Flyway、PostgreSQL 驱动、Actuator、springdoc-openapi 和测试依赖。不要在本任务生成业务表迁移。
- `local`、`test` profile；数据库、端口和服务令牌从环境变量读取；不使用提交到仓库的密钥。
- 统一 `/healthz`、`/readyz`（就绪检查数据库）；Actuator 和 `/v3/api-docs` 可用。
- 公共能力：RFC 9457 Problem Details 错误响应和校验错误、`X-Request-Id` 处理、分页基础类型、`ActorContext` 身份抽象及 local-only demo 主体解析。
- demo 主体解析必须满足 [`docs/api-and-events.md`](../../docs/api-and-events.md) 的约定：只接受 `X-Demo-Customer-Id` 或 `X-Demo-Merchant-Id` 其中之一；非 `local` profile 必须拒绝或禁用这套身份来源。缺失、同时携带或格式非法的头应返回清晰错误；主体是否存在于数据库由 T-07 在表就绪后补全校验。
- 提供测试配置，使 `./mvnw test` 不依赖本机已运行的 PostgreSQL 或 Docker。
- 更新 `backend/README.md`：版本、目录说明、启动/测试命令、环境变量、已知限制。

## 不包含

- 商品、库存、购物车、订单、审批等领域表和 API。
- 正式的 JWT/OIDC 登录、用户管理和生产权限模型。
- AI 服务、前端工程、容器与 Nginx 配置。
- Flyway 业务迁移（由 T-04 开始）。

## 交付物

- `backend/pom.xml`、Maven Wrapper、应用入口、配置文件和公共包代码。
- 公共错误处理、请求 ID、健康检查、OpenAPI 配置、ActorContext 解析器及对应测试。
- 更新后的 `backend/README.md`。

## 验收标准

- [x] 在干净环境中 `./mvnw test` 通过，且不要求预先启动 PostgreSQL/Docker。
- [x] 配置好本地 PostgreSQL 后，以 `local` profile 启动成功；`/healthz`、Actuator health 和 `/v3/api-docs` 返回成功；`/readyz` 能反映数据库可用性。
- [x] 未知路径和参数校验失败返回 `application/problem+json`，包含稳定 `code` 和 `requestId`，不泄露堆栈。
- [x] ActorContext 单元测试覆盖：合法单一 demo 头、两个头同时出现、缺失、错误 UUID、非 local profile 不接受 demo 头。
- [x] 原始代码中没有硬编码密码、令牌或供应商密钥；README 列出的环境变量与 `.env.example` 一致。
- [x] 没有提前生成领域表或 AI 服务代码；没有修改参考项目。

## 依赖与协作

- 无开工依赖。
- 下游：T-04、T-05、T-06、T-07、T-08、T-09 使用本工程；T-10/T-13 通过 HTTP 使用。
- 统一错误码、ActorContext 和内部接口鉴权约定由本任务落地，变更需通知全体执行者。

## 参考

- [`docs/architecture.md`](../../docs/architecture.md)
- [`docs/conventions.md`](../../docs/conventions.md)
- [`docs/api-and-events.md`](../../docs/api-and-events.md) 第 1 节
- 参考项目 `examples/` 的宿主 API 与 `examples/demo_common/host.py`（只读参考）
