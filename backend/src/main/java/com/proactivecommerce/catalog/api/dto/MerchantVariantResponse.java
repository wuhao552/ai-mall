package com.proactivecommerce.catalog.api.dto;

import java.util.Map;
import java.util.UUID;

public record MerchantVariantResponse(
        UUID id,
        String sku,
        String title,
        Map<String, Object> attributes,
        long priceMinor,
        String currency,
        int availableQty,
        int safetyStock,
        String status,
        int version) {
}
