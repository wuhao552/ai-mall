# 价格与促销

- 调价使用 `VARIANT_PRICE_UPDATE`，目标类型 `PRODUCT_VARIANT`；`proposedPayload` 必须同时包含整数 `priceMinor`（最小货币单位）和三位大写 `currency`，币种必须与店铺币种一致。
- 目标规格必须先用 `list_products` / `get_product` 读取，并提供当前 `baseVersion`。
- 促销使用 `PROMOTION_UPSERT`，目标类型 `MARKETING_ITEM`；`proposedPayload` 需包含 `name`、`status`、`content`、`rule`（严格规则：`PERCENT_OFF` 或 `FIXED_AMOUNT_OFF`），可选 `startsAt` / `endsAt`。
- 新建促销不要提供 `targetId` / `baseVersion`；更新已有促销时先用 `list_promotions` 读取并同时提供两者。
- 金额与规则由后端校验；不要声称促销已经生效，只说明已提交审批。