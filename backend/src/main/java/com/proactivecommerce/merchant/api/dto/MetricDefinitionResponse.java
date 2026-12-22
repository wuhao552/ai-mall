package com.proactivecommerce.merchant.api.dto;

public record MetricDefinitionResponse(
        String key,
        String label,
        String unit,
        String description) {
}
