package com.proactivecommerce.common.outbox;

import java.util.LinkedHashMap;
import java.util.Map;

/**
 * Builds the JSON event envelope defined in docs/api-and-events.md section 5.
 */
public final class OutboxEnvelope {

    private OutboxEnvelope() {
    }

    public static Map<String, Object> from(OutboxEvent event) {
        Map<String, Object> subject = new LinkedHashMap<>();
        subject.put("customerId", event.getCustomerId());
        subject.put("merchantId", event.getMerchantId());

        Map<String, Object> envelope = new LinkedHashMap<>();
        envelope.put("eventId", event.getEventId());
        envelope.put("type", event.getEventType());
        envelope.put("schemaVersion", event.getSchemaVersion());
        envelope.put("occurredAt", event.getOccurredAt());
        envelope.put("subject", subject);
        envelope.put("data", event.getPayload());
        envelope.put("traceId", event.getTraceId());
        return envelope;
    }
}
