package com.proactivecommerce.cart.api.dto;

import jakarta.validation.constraints.Min;
import jakarta.validation.constraints.NotNull;

public record UpdateCartItemRequest(
        @NotNull(message = "quantity 不能为空")
        @Min(value = 1, message = "quantity 必须大于 0") Integer quantity) {
}
