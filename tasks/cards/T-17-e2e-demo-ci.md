---
id: T-17
title: 端到端演示、种子数据与 CI
workstream: platform
suggested_owner: platform-qa
owner: unassigned
status: todo
depends_on: [T-01, T-02, T-03]
integrates_with: [T-04, T-05, T-06, T-07, T-08, T-09, T-10, T-11, T-12, T-13, T-14, T-15, T-16]
final_requires: [T-04, T-05, T-06, T-07, T-08, T-09, T-10, T-11, T-12, T-13, T-14, T-15, T-16]
---

# T-17 端到端演示、种子数据与 CI

> 当前进展（2026-12-22）：`database/seeds/load_demo_data.py`（固定 UUID + `ON CONFLICT DO NOTHING`，直接写库；因业务 API 尚未实现）、`frontend/apps/storefront/public/media/products/` 的 9 张 CC0/公有领域素材和 [`database/snapshots/`](../../database/snapshots/README.md) 的完整 SQL 快照已提前落地。容器/初始化脚本、演示脚本、CI 与基于 API 的端到端验收仍待后续完成。

## 目标

把两个服务、前端和数据库整合成一条可重复运行的演示路径，并提供种子数据、容器/本机启动脚本和 CI，使新环境能验证消费者导购与商家运营两端闭环。

## 范围

- 演示种子数据（`database/seeds/` 与加载脚本）：
  - 单商家、固定 demo 主体 ID：
    - 客户 `00000000-0000-0000-0000-000000000001`
    - 商家 `00000000-0000-0000-0000-000000000002`
  - 商品分类文本、商品、规格与库存、促销、活动、店铺政策、测试客户和演示订单；
  - 覆盖：可售/缺货/低库存、可用于降价与补货场景的商品、可触发弃购的客户/购物车；不包含真实品牌、真实人物或未授权图片；
  - 图片使用本地静态资源（当前为 9 张 CC0/公有领域实拍素材，来源见 `IMAGE-CREDITS.md`），路径由 T-06/T-15 约定，不依赖外网；
  - 种子加载幂等、可重复执行；优先使用业务 API，必须直接写库时需说明原因并验证约束。
- 本地/容器启动：
  - 为 backend、ai-agent、storefront、merchant 提供可复现的启动方式；
  - Docker 文件与 Compose（PostgreSQL 初始化创建 `commerce`、`agent` 两库，服务 healthcheck、依赖顺序、环境变量占位）；Nginx 可选但若提供需能路由 `/`、`/merchant`、`/api` 与 `/agent`；
  - 若本机没有 Docker，提供等价的本机脚本并在 README 说明；不得把未验证的 Docker 配置写成已验证。
- 演示脚本/验收路径：
  - 消费者：搜索/浏览 → 与导购 Agent 对话 → 加购 → 请求结账交接 → 演示确认订单 → 查看订单；触发并看到一条主动动作，且可 ack/dismiss；
  - 商家：查看概览 → 与商家 Agent 对话 → Agent 创建待审批变更 → 人工批准 → 变更生效、前后状态可验证；查看主动经营提醒；
  - 记忆：明确偏好后能查看并可删除；关闭主动同意后不再出现新的主动动作；
  - 需要真实 LLM 的步骤由环境变量启用；若没有可用模型，与 T-10/T-13 协作提供仅限 local/test 的脚本化/回放模式并明确标注，不得悄然跳过验收。
- CI：GitHub Actions（或等价）至少分 job 运行后端测试、AI 测试、前端（storefront/merchant）lint/test/build，并启动 PostgreSQL 服务进行数据库/契约测试；CI 不依赖真实 LLM 或密钥。
- 文档：更新根 README 的当前状态、启动/测试/演示命令、环境变量和演示账号/主体；更新 `infra/README.md`、`scripts/README.md`；不把历史过程写成文档。
- 最终验收：按任务看板逐项确认 T-01–T-16 的验收/联调，记录本环境无法验证的外部限制（例如生产认证、云部署）。

## 不包含

- 云部署、生产认证/SSO、多租户、支付、物流、批量运营、灰度发布；
- 为演示伪造真实商家/用户数据或外链图片；
- 绕过审批、同意或策略门来“让演示跑通”。

## 交付物

- 种子数据、幂等加载脚本、演示脚本。
- 容器/Compose 配置和/或本机启动脚本、PostgreSQL 初始化脚本。
- CI 配置、根 README 与相关目录 README 的更新。
- 端到端验收记录（含实际运行命令、结果和未验证项）。

## 验收标准

- [ ] 按 README 从干净环境启动时，能创建/迁移两个数据库、加载幂等种子并启动 backend、ai-agent、storefront、merchant；健康检查通过。
- [ ] 种子使用约定的 demo 主体 ID；重复加载不产生重复数据；无真实品牌/个人信息/外部图片依赖。
- [ ] 消费者故事线可演示：导购对话、加购、结账交接、演示订单、主动动作与 ack/dismiss；同意关闭和记忆删除有效。
- [ ] 商家故事线可演示：经营概览、Agent 对话、创建待审批变更、人工批准、变更生效及冲突/失败提示；Agent 没有绕过审批的路径。
- [ ] CI 中后端/AI/前端检查与数据库相关测试通过，不依赖真实 LLM；本地有 Docker 和没有 Docker 的路径均有可复现说明。
- [ ] 所有 T-04–T-16 的关键验收点有联调证据或明确的阻塞说明；未通过项不得标记为完成。
- [ ] 根 README、infra/scripts README 和演示记录完整，无密钥或敏感数据。

## 依赖与协作

- 可在 T-01/T-02/T-03 之后先开始种子、容器、CI 骨架；最终验收必须在 T-04–T-16 完成后进行。
- 与 T-10/T-13：协调仅限 local/test 的脚本化/回放模型模式；不改变生产默认行为。
- 与 T-15/T-16：使用其路由和演示流程，协调本地图片/资源路径。
- 与 T-09：用真实审批 API 验证版本冲突、幂等和审计，不用前端 mock 作为最终证据。
- 所有联调问题由对应任务修复；T-17 记录而不掩盖。

## 参考

- [`docs/architecture.md`](../../docs/architecture.md) 第 7 节
- [`docs/api-and-events.md`](../../docs/api-and-events.md)
- [`docs/task-plan.md`](../../docs/task-plan.md)
- 参考项目 `scripts/`、`examples/` 与 `scripts/verify_all.py`、`scripts/smoke_chat.py` 的演示/验证组织（只读参考）
