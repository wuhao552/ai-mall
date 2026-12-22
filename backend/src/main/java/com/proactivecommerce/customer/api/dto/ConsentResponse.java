package com.proactivecommerce.customer.api.dto;

import java.time.Instant;

public record ConsentResponse(
        String purpose,
        String channel,
        boolean granted,
        Instant updatedAt) {
}
