package com.proactivecommerce.merchant.application;

import java.util.List;
import java.util.Map;
import java.util.UUID;

public record MerchantContextInfo(
        UUID merchantId,
        String name,
        String timezone,
        String currency,
        List<Map<String, Object>> policies) {

    public MerchantContextInfo {
        policies = policies == null ? List.of() : List.copyOf(policies);
    }
}
