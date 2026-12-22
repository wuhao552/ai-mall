package com.proactivecommerce.catalog.api.dto;

import java.util.Map;
import java.util.UUID;

public record ProductVariantResponse(
        UUID id,
        String sku,
        String title,
        Map<String, Object> attributes,
        long priceMinor,
        String currency,
        boolean available) {
}
