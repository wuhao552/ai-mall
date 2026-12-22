package com.proactivecommerce.behavior.api.dto;

import java.time.Instant;
import java.util.UUID;

public record BehaviorInterestItem(UUID customerId, Instant lastOccurredAt) {
}
