package com.proactivecommerce.merchant.api.dto;

import java.util.UUID;

public record ProductPerformanceItemResponse(
        UUID productId,
        String productTitle,
        long unitsSold,
        long salesMinor,
        String currency) {
}
