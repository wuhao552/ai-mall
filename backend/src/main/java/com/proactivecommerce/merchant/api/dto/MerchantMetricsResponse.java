package com.proactivecommerce.merchant.api.dto;

public record MerchantMetricsResponse(
        long gmvMinor,
        long orderCount,
        long unitsSold,
        long lowStockVariantCount,
        long pendingChangeCount,
        long activePromotionCount,
        long activeCampaignCount) {
}
