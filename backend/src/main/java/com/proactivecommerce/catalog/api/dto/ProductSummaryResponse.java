package com.proactivecommerce.catalog.api.dto;

import java.util.List;
import java.util.UUID;

public record ProductSummaryResponse(
        UUID id,
        UUID merchantId,
        String title,
        String category,
        String description,
        List<ProductImageResponse> images,
        long minPriceMinor,
        long maxPriceMinor,
        String currency) {
}
