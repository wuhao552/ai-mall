package com.proactivecommerce.promotion.application;

import java.util.UUID;

public record AppliedPromotion(
        UUID promotionId,
        String name,
        String type,
        long discountMinor) {
}
