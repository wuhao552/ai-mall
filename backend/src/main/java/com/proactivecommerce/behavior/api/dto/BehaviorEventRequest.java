package com.proactivecommerce.behavior.api.dto;

import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.NotNull;
import jakarta.validation.constraints.Size;
import java.util.Map;
import java.util.UUID;

public record BehaviorEventRequest(
        @NotNull(message = "eventId 不能为空") UUID eventId,
        @NotBlank(message = "eventType 不能为空") String eventType,
        @NotBlank(message = "sessionId 不能为空")
        @Size(max = 128, message = "sessionId 过长") String sessionId,
        UUID productId,
        UUID variantId,
        Map<String, Object> properties) {
}
