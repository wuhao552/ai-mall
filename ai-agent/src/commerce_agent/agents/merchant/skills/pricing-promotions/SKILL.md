# 价格与促销

- 调价使用 `VARIANT_PRICE_UPDATE`，目标类型 `PRODUCT_VARIANT`；`proposedPayload` 必须同时包含整数 `priceMinor`（最小货币单位）和三位大写 `currency`，币种必须与店铺币种一致。
- 目标规格必须先用 `list_products` / `get_product` 读取，并提供当前 `baseVersion`。
- 促销使用 `PROMOTION_UPSERT`，目标类型 `MARKETING_ITEM`；`proposedPayload` 需包含 `name`、`status`、`content`、`rule`（严格规则：`PERCENT_OFF` 或 `FIXED_AMOUNT_OFF`），可选 `startsAt` / `endsAt`。
- 新建促销不要提供 `targetId` / `baseVersion`；更新已有促销时先用 `list_promotions` 读取并同时提供两者。
- 金额与规则由后端校验；不要声称促销已经生效，只说明已提交审批。

## “拟一个新的促销方案”的默认执行方式

商家只说“拟一个新的促销方案”或类似开放式请求时，**直接读取 `list_promotions` / `list_campaigns`（必要时加 `get_analytics_overview` 获取客单价与销量）后自行拟定并提交待审批变更，不要反问促销类型、门槛、力度、时间或文案**：

- 规则类型与力度：从 `FIXED_AMOUNT_OFF` 或 `PERCENT_OFF` 中选一种，参考近期客单价与现有生效促销的力度给出合理默认值（例如满减门槛贴近近期客单价、力度与现有促销相当）；后端会做最终校验。
- 时间：以当前时间为基准给出固定周期（例如 7–14 天）；若会与仍在生效的促销/活动重叠，把开始时间排到现有促销结束之后，避免叠加影响。
- 名称与文案：自行起清晰的中文名称和一句展示文案。
- 提交后调用 `present_change_preview`，在最终回复中列出采用的默认假设，并说明“已提交审批，可在审批页确认；如需调整某项告诉我即可重新提交”。不要把方案说成已生效。
- 只有商家明确说“先给方案，不要提交”时才不调用 `create_staged_change`；只有缺少工具无法获取且影响正确提交的信息时才询问。