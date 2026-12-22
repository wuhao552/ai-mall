package com.proactivecommerce.catalog.api.dto;

import java.time.Instant;
import java.util.List;
import java.util.Map;
import java.util.UUID;

public record MerchantProductResponse(
        UUID id,
        UUID merchantId,
        String title,
        String category,
        String description,
        Map<String, Object> attributes,
        List<ProductImageResponse> images,
        String status,
        int version,
        Instant createdAt,
        Instant updatedAt,
        List<MerchantVariantResponse> variants) {
}
