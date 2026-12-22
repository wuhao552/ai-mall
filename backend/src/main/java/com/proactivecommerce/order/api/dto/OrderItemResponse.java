package com.proactivecommerce.order.api.dto;

import java.util.UUID;

public record OrderItemResponse(
        UUID productId,
        UUID variantId,
        String sku,
        String productTitle,
        String variantTitle,
        String imageUrl,
        long unitPriceMinor,
        int quantity,
        long lineTotalMinor,
        String currency) {
}
