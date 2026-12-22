package com.proactivecommerce.merchant.api.dto;

import java.time.Instant;
import java.util.List;
import java.util.UUID;

public record ProductPerformanceResponse(
        UUID merchantId,
        Instant from,
        Instant to,
        String timezone,
        String currency,
        List<ProductPerformanceItemResponse> items,
        List<MetricDefinitionResponse> definitions) {

    public ProductPerformanceResponse {
        items = items == null ? List.of() : List.copyOf(items);
        definitions = definitions == null ? List.of() : List.copyOf(definitions);
    }
}
