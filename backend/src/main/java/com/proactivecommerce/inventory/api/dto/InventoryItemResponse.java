package com.proactivecommerce.inventory.api.dto;

import java.util.Map;
import java.util.UUID;

public record InventoryItemResponse(
        UUID variantId,
        UUID productId,
        String productTitle,
        String sku,
        String variantTitle,
        Map<String, Object> attributes,
        long priceMinor,
        String currency,
        int availableQty,
        int safetyStock,
        String status,
        int version) {
}
