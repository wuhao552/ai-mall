package com.proactivecommerce.merchant.api.dto;

import java.util.List;
import java.util.UUID;

public record MerchantContextResponse(
        UUID merchantId,
        String name,
        String timezone,
        String currency,
        List<StorePolicyResponse> policies) {

    public MerchantContextResponse {
        policies = policies == null ? List.of() : List.copyOf(policies);
    }
}
