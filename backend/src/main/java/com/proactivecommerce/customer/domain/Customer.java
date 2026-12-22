package com.proactivecommerce.customer.domain;

import com.proactivecommerce.merchant.domain.Merchant;
import jakarta.persistence.Column;
import jakarta.persistence.Entity;
import jakarta.persistence.FetchType;
import jakarta.persistence.Id;
import jakarta.persistence.JoinColumn;
import jakarta.persistence.ManyToOne;
import jakarta.persistence.PrePersist;
import jakarta.persistence.PreUpdate;
import jakarta.persistence.Table;
import java.time.Instant;
import java.util.Objects;
import java.util.UUID;

@Entity
@Table(name = "customers")
public class Customer {

    @Id
    private UUID id;

    @ManyToOne(fetch = FetchType.LAZY, optional = false)
    @JoinColumn(name = "merchant_id", nullable = false)
    private Merchant merchant;

    @Column(name = "display_name", nullable = false, columnDefinition = "text")
    private String displayName;

    @Column(nullable = false, columnDefinition = "text")
    private String locale = "zh-CN";

    @Column(nullable = false, columnDefinition = "text")
    private String timezone = "Asia/Shanghai";

    @Column(name = "proactive_opt_in", nullable = false)
    private boolean proactiveOptIn;

    @Column(name = "proactive_opt_in_updated_at")
    private Instant proactiveOptInUpdatedAt;

    @Column(name = "created_at", nullable = false)
    private Instant createdAt;

    @Column(name = "updated_at", nullable = false)
    private Instant updatedAt;

    protected Customer() {
    }

    public Customer(UUID id, Merchant merchant, String displayName) {
        this.id = Objects.requireNonNull(id, "id");
        this.merchant = Objects.requireNonNull(merchant, "merchant");
        this.displayName = Objects.requireNonNull(displayName, "displayName");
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

    public UUID getId() {
        return id;
    }

    public Merchant getMerchant() {
        return merchant;
    }

    public String getDisplayName() {
        return displayName;
    }

    public String getLocale() {
        return locale;
    }

    public String getTimezone() {
        return timezone;
    }

    public boolean isProactiveOptIn() {
        return proactiveOptIn;
    }

    public void setProactiveOptIn(boolean proactiveOptIn) {
        this.proactiveOptIn = proactiveOptIn;
    }

    public Instant getProactiveOptInUpdatedAt() {
        return proactiveOptInUpdatedAt;
    }

    public void setProactiveOptInUpdatedAt(Instant proactiveOptInUpdatedAt) {
        this.proactiveOptInUpdatedAt = proactiveOptInUpdatedAt;
    }

    public Instant getCreatedAt() {
        return createdAt;
    }

    public Instant getUpdatedAt() {
        return updatedAt;
    }
}
