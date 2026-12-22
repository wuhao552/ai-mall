package com.proactivecommerce.merchant.api.dto;

import java.time.Instant;
import java.util.List;
import java.util.UUID;

public record MerchantAnalyticsOverviewResponse(
        UUID merchantId,
        Instant from,
        Instant to,
        String timezone,
        String currency,
        MerchantMetricsResponse metrics,
        List<MetricDefinitionResponse> definitions) {

    public MerchantAnalyticsOverviewResponse {
        definitions = definitions == null ? List.of() : List.copyOf(definitions);
    }
}
