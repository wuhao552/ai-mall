package com.proactivecommerce.order.api.dto;

import com.proactivecommerce.order.domain.OrderStatus;
import java.time.Instant;
import java.util.List;
import java.util.UUID;

public record OrderResponse(
        UUID id,
        UUID customerId,
        UUID merchantId,
        OrderStatus status,
        List<OrderItemResponse> items,
        long subtotalMinor,
        long discountMinor,
        long totalMinor,
        String currency,
        Instant createdAt,
        Instant confirmedAt) {

    public OrderResponse {
        items = items == null ? List.of() : List.copyOf(items);
    }
}
