package com.proactivecommerce.catalog.application;

import com.proactivecommerce.catalog.domain.ProductStatus;
import java.util.Map;

/**
 * Partial metadata update used by the approval executor; null fields are left unchanged.
 */
public record ProductMetadataUpdate(
        String title,
        String description,
        String category,
        Map<String, Object> attributes,
        ProductStatus status) {
}
