package com.proactivecommerce.inventory.application;

import java.util.UUID;

public record InventoryAdjustmentResult(
        UUID variantId,
        UUID productId,
        UUID merchantId,
        int previousAvailableQty,
        int availableQty,
        int previousSafetyStock,
        int safetyStock,
        int previousVersion,
        int version) {
}
