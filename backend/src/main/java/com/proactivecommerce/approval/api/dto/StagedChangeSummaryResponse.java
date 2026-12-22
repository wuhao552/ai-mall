package com.proactivecommerce.approval.api.dto;

import java.time.Instant;
import java.util.UUID;

public record StagedChangeSummaryResponse(
        UUID id,
        UUID merchantId,
        String changeType,
        String targetType,
        UUID targetId,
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
        Instant updatedAt) {
}
