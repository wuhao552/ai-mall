package com.proactivecommerce.approval.api.dto;

import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.NotNull;
import jakarta.validation.constraints.Positive;
import java.util.Map;
import java.util.UUID;

public record CreateStagedChangeRequest(
        @NotBlank(message = "changeType 不能为空") String changeType,
        @NotBlank(message = "targetType 不能为空") String targetType,
        UUID targetId,
        @NotNull(message = "proposedPayload 不能为空") Map<String, Object> proposedPayload,
        @NotBlank(message = "rationale 不能为空") String rationale,
        @Positive(message = "baseVersion 必须为正整数") Integer baseVersion) {
}
