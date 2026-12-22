package com.proactivecommerce.merchant.api.dto;

import java.time.Instant;
import java.util.Map;
import java.util.UUID;

public record MarketingItemResponse(
        UUID id,
        UUID merchantId,
        String kind,
        String name,
        String status,
        Instant startsAt,
        Instant endsAt,
        Map<String, Object> rule,
        Map<String, Object> content,
        int version,
        Instant createdAt,
        Instant updatedAt) {
}
