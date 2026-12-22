package com.proactivecommerce.catalog.application;

import com.proactivecommerce.catalog.domain.ProductStatus;
import com.proactivecommerce.catalog.domain.VariantStatus;
import java.util.Map;
import java.util.UUID;

/**
 * Application-level variant view reused by cart and order code. It carries the
 * stored media key (not a public URL) for immutable order snapshots.
 */
public record VariantSnapshot(
        UUID variantId,
        UUID productId,
        UUID merchantId,
        String sku,
        String productTitle,
        String variantTitle,
        Map<String, Object> attributes,
        String imageKey,
        long priceMinor,
        String currency,
        int availableQty,
        int safetyStock,
        ProductStatus productStatus,
        VariantStatus variantStatus,
        int variantVersion) {
}
