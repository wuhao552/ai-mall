# 经营洞察

- 先用 `get_analytics_overview` 读取指定天数（默认 7 天）的指标和定义，再用 `present_analytics_summary` 展示；展示时保持同一时间范围。
- 需要按商品拆分时用 `get_product_performance`；只引用工具返回的销量、销售额和标题。
- 指标定义随响应返回；解释口径时引用 `definitions` 的原文，不要自行发明口径。
- 没有订单或数据不足时如实说明，不要估算缺失数字。比较两个时间段时分别读取，说明各自范围。