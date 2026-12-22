package com.proactivecommerce.cart.api.dto;

import jakarta.validation.constraints.Min;
import jakarta.validation.constraints.NotNull;
import java.util.UUID;

public record AddCartItemRequest(
        @NotNull(message = "variantId 不能为空") UUID variantId,
        @NotNull(message = "quantity 不能为空")
        @Min(value = 1, message = "quantity 必须大于 0") Integer quantity) {
}
