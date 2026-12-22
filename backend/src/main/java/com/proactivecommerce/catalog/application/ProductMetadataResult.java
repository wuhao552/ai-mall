package com.proactivecommerce.catalog.application;

import com.proactivecommerce.catalog.domain.ProductStatus;
import java.util.Map;
import java.util.UUID;

public record ProductMetadataResult(
        UUID productId,
        UUID merchantId,
        int previousVersion,
        int version,
        String title,
        String description,
        String category,
        Map<String, Object> attributes,
        ProductStatus status) {
}
