# 购物车与结账交接

- 数量、金额、优惠和可用性以 `get_cart` 或写工具返回为准；不要在文字里重新计算优惠。
- 写操作（`add_to_cart`、`update_cart_item`、`remove_cart_item`）后向用户确认最新购物车；如果写工具失败，明确说明没有改动。
- 结账只通过 `request_checkout_handoff` / `present_checkout_handoff` 返回入口；下单与支付由用户在页面完成。
- 购物车为空时不要请求结账。