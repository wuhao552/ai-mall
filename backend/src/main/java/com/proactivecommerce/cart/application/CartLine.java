package com.proactivecommerce.cart.application;

import java.util.UUID;

public record CartLine(UUID itemId, UUID variantId, int quantity) {
}
