package com.proactivecommerce.order.application;

import java.util.UUID;

public record ProductSalesSummary(
        UUID productId,
        String productTitle,
        long unitsSold,
        long salesMinor,
        String currency) {
}
