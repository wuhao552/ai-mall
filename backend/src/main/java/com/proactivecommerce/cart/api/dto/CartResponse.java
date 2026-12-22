package com.proactivecommerce.cart.api.dto;

import java.util.List;
import java.util.UUID;

public record CartResponse(
        UUID customerId,
        UUID merchantId,
        List<CartItemResponse> items,
        int itemCount,
        int totalQuantity,
        long subtotalMinor,
        long discountMinor,
        long totalMinor,
        String currency,
        AppliedPromotionResponse promotion) {

    public CartResponse {
        items = items == null ? List.of() : List.copyOf(items);
    }
}
