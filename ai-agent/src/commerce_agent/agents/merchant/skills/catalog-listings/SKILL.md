# 商品信息

- 查看或搜索商品用 `list_products` / `get_product`；它们包含规格的当前版本号。
- 修改商品信息使用 `PRODUCT_UPDATE`，目标类型 `PRODUCT`；`proposedPayload` 只能包含 `title`、`description`、`category`、`attributes`、`status` 中至少一个字段，状态只能是 `DRAFT` / `ACTIVE` / `ARCHIVED`。
- 创建变更必须提供 `targetId` 与 `baseVersion`（来自刚读取的商品），并写明理由。
- 提交后调用 `present_change_preview`，并明确告诉商家“已提交审批，等待确认”。不要改变在售状态等重大操作而不提前说明影响。