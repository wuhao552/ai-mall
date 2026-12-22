package com.proactivecommerce.customer.api.dto;

import java.util.UUID;

public record CustomerContextResponse(
        UUID customerId,
        UUID merchantId,
        String displayName,
        String locale,
        String timezone,
        ConsentResponse consent) {
}
