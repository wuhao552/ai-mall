package com.proactivecommerce.cart.api.dto;

import java.util.UUID;

public record AppliedPromotionResponse(
        UUID promotionId,
        String name,
        String type,
        long discountMinor) {
}
