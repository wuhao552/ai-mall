---
id: T-XX
title: 任务标题
workstream: backend | ai | frontend | platform | qa
suggested_owner: backend-agent | ai-agent | frontend-agent | platform-qa
owner: unassigned
status: todo
depends_on: []
integrates_with: []
---

# T-XX 任务标题

## 目标

一句话说明完成后系统能做什么、谁可以使用。

## 范围

- 必须完成的实现或文档项。
- 新增/修改的路径与接口。
- 必须覆盖的测试。

范围描述目标与验收边界；满足目标、验收标准、契约和安全边界的等效实现方式可自主选择。

## 不包含

- 明确不在本任务内的内容，避免范围膨胀。

“不包含”表示本任务的默认范围；接管/重构确有必要时，可按 [`AGENTS.md`](../AGENTS.md) 的“约束层级与接管模式”拆分为新任务。

## 交付物

- 代码、迁移、配置、脚本或文档。
- 更新的任务卡与 README。

## 验收标准

- [ ] 可运行的验证命令及预期结果。
- [ ] 业务场景/边界条件/失败路径已验证。
- [ ] 契约和数据模型文档已同步。

## 依赖与协作

- `depends_on`：开工前必须存在的产物。
- `integrates_with`：最终验收需要联调的上下游；未联调时明确记录。
- 需要通知的任务执行者和需要确认的接口。

## 参考

- 文档中的相关章节。
- 参考项目中的对应文件（只读参考）。
