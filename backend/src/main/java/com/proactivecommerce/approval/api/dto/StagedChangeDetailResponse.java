package com.proactivecommerce.approval.api.dto;

import java.time.Instant;
import java.util.List;
import java.util.Map;
import java.util.UUID;

public record StagedChangeDetailResponse(
        UUID id,
        UUID merchantId,
        String changeType,
        String targetType,
        UUID targetId,
        Map<String, Object> proposedPayload,
        String rationale,
        String status,
        String requestedByType,
        UUID requestedById,
        String idempotencyKey,
        Integer baseVersion,
        UUID decidedBy,
        Instant decidedAt,
        Instant appliedAt,
        String decisionNote,
        Instant expiresAt,
        Instant createdAt,
        Instant updatedAt,
        Map<String, Object> currentTarget,
        List<ChangeDiffItem> diff) {

    public StagedChangeDetailResponse {
        diff = diff == null ? List.of() : List.copyOf(diff);
    }
}
