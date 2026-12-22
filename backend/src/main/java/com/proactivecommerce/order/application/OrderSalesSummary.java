package com.proactivecommerce.order.application;

public record OrderSalesSummary(
        long gmvMinor,
        int orderCount,
        long unitsSold) {
}
