package com.proactivecommerce.catalog.application;

import com.proactivecommerce.catalog.domain.ProductStatus;
import java.util.Map;
import java.util.UUID;

public record ProductAdminSnapshot(
        UUID productId,
        UUID merchantId,
        String title,
        String description,
        String category,
        Map<String, Object> attributes,
        ProductStatus status,
        int version) {
}
