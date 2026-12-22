package com.proactivecommerce.customer.api.dto;

import java.util.UUID;

public record MeResponse(
        String actorType,
        UUID id,
        UUID merchantId,
        String displayName,
        String locale,
        String timezone,
        String currency) {
}
