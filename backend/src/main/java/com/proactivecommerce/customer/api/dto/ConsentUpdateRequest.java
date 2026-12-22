package com.proactivecommerce.customer.api.dto;

import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.NotNull;

public record ConsentUpdateRequest(
        @NotBlank(message = "purpose 不能为空") String purpose,
        @NotBlank(message = "channel 不能为空") String channel,
        @NotNull(message = "granted 不能为空") Boolean granted) {
}
