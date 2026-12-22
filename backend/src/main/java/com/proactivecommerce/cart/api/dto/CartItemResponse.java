package com.proactivecommerce.cart.api.dto;

import java.util.Map;
import java.util.UUID;

public record CartItemResponse(
        UUID id,
        UUID variantId,
        UUID productId,
        String productTitle,
        String variantTitle,
        String sku,
        Map<String, Object> attributes,
        String imageUrl,
        long unitPriceMinor,
        String currency,
        int quantity,
        long lineTotalMinor,
        boolean available,
        int availableQty) {
}
