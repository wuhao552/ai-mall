package com.proactivecommerce.order.application;

import com.proactivecommerce.order.api.dto.OrderResponse;

public record OrderCreationResult(OrderResponse order, boolean created) {
}
