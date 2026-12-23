# 营销活动

- 活动是 `kind=CAMPAIGN`，使用 `CAMPAIGN_UPSERT`，目标类型 `MARKETING_ITEM`；活动不参与成交价计算。
- `proposedPayload` 需包含 `name`、`status`、`content`，可选 `startsAt` / `endsAt`；`rule` 省略、null 或空对象 `{}`。
- 新建活动不要提供 `targetId` / `baseVersion`；更新已有活动先用 `list_campaigns` 读取并同时提供两者。
- 不要为活动承诺折扣金额；展示活动与状态以服务端返回为准。提交后说明需要商家在审批页确认。