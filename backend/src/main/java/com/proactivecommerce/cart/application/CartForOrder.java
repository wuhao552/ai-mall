package com.proactivecommerce.cart.application;

import java.util.List;
import java.util.UUID;

public record CartForOrder(
        UUID customerId,
        UUID merchantId,
        String currency,
        List<CartLine> items) {

    public CartForOrder {
        items = items == null ? List.of() : List.copyOf(items);
    }
}
