package com.proactivecommerce.inventory.application;

import java.util.UUID;

public record InventoryDeductionResult(
        UUID variantId,
        UUID productId,
        UUID merchantId,
        int previousAvailableQty,
        int availableQty,
        int safetyStock,
        boolean thresholdCrossed) {
}
