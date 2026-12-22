package com.proactivecommerce.approval.domain;

import jakarta.persistence.Column;
import jakarta.persistence.Entity;
import jakarta.persistence.EnumType;
import jakarta.persistence.Enumerated;
import jakarta.persistence.Id;
import jakarta.persistence.PrePersist;
import jakarta.persistence.PreUpdate;
import jakarta.persistence.Table;
import java.time.Instant;
import java.util.LinkedHashMap;
import java.util.Map;
import java.util.Objects;
import java.util.UUID;
import org.hibernate.annotations.JdbcTypeCode;
import org.hibernate.type.SqlTypes;

@Entity
@Table(name = "staged_changes")
public class StagedChange {

    @Id
    private UUID id;

    @Column(name = "merchant_id", nullable = false)
    private UUID merchantId;

    @Enumerated(EnumType.STRING)
    @Column(name = "change_type", nullable = false, columnDefinition = "text")
    private ChangeType changeType;

    @Enumerated(EnumType.STRING)
    @Column(name = "target_type", nullable = false, columnDefinition = "text")
    private ChangeTargetType targetType;

    @Column(name = "target_id")
    private UUID targetId;

    @JdbcTypeCode(SqlTypes.JSON)
    @Column(name = "proposed_payload", nullable = false, columnDefinition = "jsonb")
    private Map<String, Object> proposedPayload = new LinkedHashMap<>();

    @Column(nullable = false, columnDefinition = "text")
    private String rationale;

    @Enumerated(EnumType.STRING)
    @Column(nullable = false, columnDefinition = "text")
    private StagedChangeStatus status = StagedChangeStatus.PENDING;

    @Enumerated(EnumType.STRING)
    @Column(name = "requested_by_type", nullable = false, columnDefinition = "text")
    private RequestedByType requestedByType;

    @Column(name = "requested_by_id", nullable = false)
    private UUID requestedById;

    @Column(name = "idempotency_key", nullable = false, columnDefinition = "text")
    private String idempotencyKey;

    @Column(name = "base_version")
    private Integer baseVersion;

    @Column(name = "decided_by")
    private UUID decidedBy;

    @Column(name = "decided_at")
    private Instant decidedAt;

    @Column(name = "applied_at")
    private Instant appliedAt;

    @Column(name = "decision_note", columnDefinition = "text")
    private String decisionNote;

    @Column(name = "expires_at")
    private Instant expiresAt;

    @Column(name = "created_at", nullable = false)
    private Instant createdAt;

    @Column(name = "updated_at", nullable = false)
    private Instant updatedAt;

    protected StagedChange() {
    }

    public StagedChange(UUID id, UUID merchantId, ChangeType changeType, ChangeTargetType targetType,
            UUID targetId, Map<String, Object> proposedPayload, String rationale,
            RequestedByType requestedByType, UUID requestedById, String idempotencyKey,
            Integer baseVersion, Instant expiresAt) {
        this.id = Objects.requireNonNull(id, "id");
        this.merchantId = Objects.requireNonNull(merchantId, "merchantId");
        this.changeType = Objects.requireNonNull(changeType, "changeType");
        this.targetType = Objects.requireNonNull(targetType, "targetType");
        this.targetId = targetId;
        this.proposedPayload = proposedPayload == null
                ? new LinkedHashMap<>()
                : new LinkedHashMap<>(proposedPayload);
        this.rationale = Objects.requireNonNull(rationale, "rationale");
        this.requestedByType = Objects.requireNonNull(requestedByType, "requestedByType");
        this.requestedById = Objects.requireNonNull(requestedById, "requestedById");
        this.idempotencyKey = Objects.requireNonNull(idempotencyKey, "idempotencyKey");
        this.baseVersion = baseVersion;
        this.expiresAt = expiresAt;
        Instant now = Instant.now();
        this.createdAt = now;
        this.updatedAt = now;
    }

    @PrePersist
    void prePersist() {
        Instant now = Instant.now();
        if (createdAt == null) {
            createdAt = now;
        }
        if (updatedAt == null) {
            updatedAt = createdAt;
        }
    }

    @PreUpdate
    void preUpdate() {
        updatedAt = Instant.now();
    }

    public void markApplied(UUID decidedBy, Instant now, String note) {
        this.status = StagedChangeStatus.APPLIED;
        this.decidedBy = decidedBy;
        this.decidedAt = now;
        this.appliedAt = now;
        this.decisionNote = note;
        this.updatedAt = now;
    }

    public void markRejected(UUID decidedBy, Instant now, String note) {
        this.status = StagedChangeStatus.REJECTED;
        this.decidedBy = decidedBy;
        this.decidedAt = now;
        this.appliedAt = null;
        this.decisionNote = note;
        this.updatedAt = now;
    }

    public void markExpired(Instant now) {
        this.status = StagedChangeStatus.EXPIRED;
        this.updatedAt = now;
    }

    public UUID getId() {
        return id;
    }

    public UUID getMerchantId() {
        return merchantId;
    }

    public ChangeType getChangeType() {
        return changeType;
    }

    public ChangeTargetType getTargetType() {
        return targetType;
    }

    public UUID getTargetId() {
        return targetId;
    }

    public Map<String, Object> getProposedPayload() {
        return proposedPayload;
    }

    public String getRationale() {
        return rationale;
    }

    public StagedChangeStatus getStatus() {
        return status;
    }

    public RequestedByType getRequestedByType() {
        return requestedByType;
    }

    public UUID getRequestedById() {
        return requestedById;
    }

    public String getIdempotencyKey() {
        return idempotencyKey;
    }

    public Integer getBaseVersion() {
        return baseVersion;
    }

    public UUID getDecidedBy() {
        return decidedBy;
    }

    public Instant getDecidedAt() {
        return decidedAt;
    }

    public Instant getAppliedAt() {
        return appliedAt;
    }

    public String getDecisionNote() {
        return decisionNote;
    }

    public Instant getExpiresAt() {
        return expiresAt;
    }

    public Instant getCreatedAt() {
        return createdAt;
    }

    public Instant getUpdatedAt() {
        return updatedAt;
    }
}
