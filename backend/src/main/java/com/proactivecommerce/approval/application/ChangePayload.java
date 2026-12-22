package com.proactivecommerce.approval.application;

import com.proactivecommerce.catalog.domain.ProductStatus;
import com.proactivecommerce.promotion.domain.MarketingItemKind;
import com.proactivecommerce.promotion.domain.MarketingItemStatus;
import java.time.Instant;
import java.util.Map;

/**
 * Strictly validated payloads for the five allowed change types.
 */
public sealed interface ChangePayload
        permits ChangePayload.ProductUpdate, ChangePayload.VariantPrice,
        ChangePayload.InventoryAdjust, ChangePayload.MarketingUpsert {

    record ProductUpdate(String title, String description, String category,
            Map<String, Object> attributes, ProductStatus status) implements ChangePayload {
    }

    record VariantPrice(long priceMinor, String currency) implements ChangePayload {
    }

    record InventoryAdjust(Integer availableQty, Integer safetyStock) implements ChangePayload {
    }

    record MarketingUpsert(MarketingItemKind kind, String name, MarketingItemStatus status,
            Instant startsAt, Instant endsAt, Map<String, Object> rule, Map<String, Object> content)
            implements ChangePayload {
    }
}
