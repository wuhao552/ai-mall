# 库存与补货

- 用 `list_inventory` 读取库存、安全库存和规格版本；低库存判断以 `availableQty <= safetyStock` 为准。
- 补货或调整使用 `INVENTORY_ADJUST`，目标类型 `PRODUCT_VARIANT`；`proposedPayload` 是绝对值：`availableQty` 和/或 `safetyStock`，不要传增量。
- 提供 `targetId` 与 `baseVersion`（来自刚读取的规格）；若工具返回 `STALE_TARGET_VERSION`，重新读取后再拟。
- 提交后用 `present_change_preview` 展示，并说明需要商家在审批页确认。你无法直接调整库存。