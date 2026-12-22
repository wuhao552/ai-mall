package com.proactivecommerce.inventory.application;

import java.util.UUID;

public record PriceChangeResult(
        UUID variantId,
        UUID productId,
        UUID merchantId,
        long previousPriceMinor,
        long priceMinor,
        String previousCurrency,
        String currency,
        int previousVersion,
        int version) {
}
