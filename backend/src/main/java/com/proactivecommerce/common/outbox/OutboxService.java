package com.proactivecommerce.common.outbox;

import com.proactivecommerce.common.web.RequestIdFilter;
import java.time.Instant;
import java.util.LinkedHashMap;
import java.util.Map;
import java.util.Objects;
import java.util.UUID;
import org.slf4j.MDC;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Propagation;
import org.springframework.transaction.annotation.Transactional;

/**
 * Shared transactional outbox writer. Callers must already have a transaction
 * so the event row commits or rolls back together with the business change.
 */
@Service
public class OutboxService {

    private final OutboxEventRepository repository;

    public OutboxService(OutboxEventRepository repository) {
        this.repository = repository;
    }

    @Transactional(propagation = Propagation.MANDATORY)
    public UUID append(String eventType, UUID merchantId, UUID customerId, Map<String, Object> data) {
        UUID eventId = UUID.randomUUID();
        appendNew(eventId, eventType, 1, Instant.now(), merchantId, customerId, data, null);
        return eventId;
    }

    /**
     * Appends an event with a caller-supplied id. Returns false when that id
     * already exists, which is how behavior-event idempotency is implemented.
     */
    @Transactional(propagation = Propagation.MANDATORY)
    public boolean appendIfAbsent(UUID eventId, String eventType, int schemaVersion, Instant occurredAt,
            UUID merchantId, UUID customerId, Map<String, Object> data, UUID traceId) {
        Objects.requireNonNull(eventId, "eventId");
        if (repository.existsById(eventId)) {
            return false;
        }
        appendNew(eventId, eventType, schemaVersion, occurredAt, merchantId, customerId, data, traceId);
        return true;
    }

    private void appendNew(UUID eventId, String eventType, int schemaVersion, Instant occurredAt,
            UUID merchantId, UUID customerId, Map<String, Object> data, UUID traceId) {
        if (eventType == null || eventType.isBlank()) {
            throw new IllegalArgumentException("eventType must not be blank");
        }
        if (schemaVersion <= 0) {
            throw new IllegalArgumentException("schemaVersion must be positive");
        }
        Objects.requireNonNull(occurredAt, "occurredAt");
        Objects.requireNonNull(data, "data");
        Instant now = Instant.now();
        OutboxEvent event = new OutboxEvent(
                eventId,
                eventType,
                schemaVersion,
                occurredAt,
                merchantId,
                customerId,
                new LinkedHashMap<>(data),
                resolveTraceId(traceId),
                OutboxStatus.PENDING,
                0,
                now,
                null,
                null,
                now,
                now);
        repository.save(event);
    }

    private static UUID resolveTraceId(UUID traceId) {
        if (traceId != null) {
            return traceId;
        }
        String requestId = MDC.get(RequestIdFilter.MDC_KEY);
        if (requestId != null) {
            try {
                return UUID.fromString(requestId);
            } catch (IllegalArgumentException ignored) {
                // fall through to a generated trace id
            }
        }
        return UUID.randomUUID();
    }
}
