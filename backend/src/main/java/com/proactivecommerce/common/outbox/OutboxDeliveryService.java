package com.proactivecommerce.common.outbox;

import com.proactivecommerce.common.web.CommonHeaders;
import java.time.Instant;
import java.util.Objects;
import java.util.UUID;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.http.MediaType;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.web.client.RestClient;
import org.springframework.web.client.RestClientException;
import org.springframework.web.client.RestClientResponseException;

/**
 * Delivers one claimed outbox row. The row lock (FOR UPDATE SKIP LOCKED) is
 * held while sending, so competing instances skip the same event. Only a 2xx
 * response marks the event published; failures follow the bounded retry/backoff policy.
 */
@Service
public class OutboxDeliveryService {

    private static final Logger log = LoggerFactory.getLogger(OutboxDeliveryService.class);
    private static final int MAX_ERROR_LENGTH = 500;

    private final OutboxEventRepository repository;
    private final RestClient restClient;
    private final String internalToken;
    private final int maxAttempts;
    private final long backoffBaseMs;
    private final long backoffMaxMs;

    public OutboxDeliveryService(OutboxEventRepository repository,
            RestClient outboxRestClient,
            @Value("${app.outbox.internal-token:${INTERNAL_AGENT_TOKEN:}}") String internalToken,
            @Value("${app.outbox.max-attempts:5}") int maxAttempts,
            @Value("${app.outbox.backoff-base-ms:5000}") long backoffBaseMs,
            @Value("${app.outbox.backoff-max-ms:300000}") long backoffMaxMs) {
        this.repository = repository;
        this.restClient = outboxRestClient;
        this.internalToken = internalToken;
        this.maxAttempts = maxAttempts;
        this.backoffBaseMs = backoffBaseMs;
        this.backoffMaxMs = backoffMaxMs;
    }

    @Transactional
    public void deliver(UUID eventId) {
        Objects.requireNonNull(eventId, "eventId");
        Instant now = Instant.now();
        // 锁定可投递记录；已被其他实例领取的事件不会重复占用。
        OutboxEvent event = repository.lockDeliverable(eventId, now).orElse(null);
        if (event == null) {
            return;
        }
        int attempts = event.getAttempts() + 1;
        event.setAttempts(attempts);
        event.setUpdatedAt(now);
        try {
            // 业务数据与 Outbox 已先行落库；只有 2xx 才确认成功，其余异常进入有界退避。
            restClient.post()
                    .uri("/internal/v1/events")
                    .header(CommonHeaders.INTERNAL_TOKEN, internalToken)
                    .contentType(MediaType.APPLICATION_JSON)
                    .body(OutboxEnvelope.from(event))
                    .retrieve()
                    .toBodilessEntity();
            event.setStatus(OutboxStatus.PUBLISHED);
            event.setPublishedAt(Instant.now());
            event.setLastError(null);
            log.info("Outbox event published eventId={} type={} attempts={}",
                    event.getEventId(), event.getEventType(), attempts);
        } catch (RestClientResponseException ex) {
            markFailure(event, attempts, "HTTP " + ex.getStatusCode().value());
        } catch (RestClientException ex) {
            markFailure(event, attempts, errorName(ex));
        } catch (RuntimeException ex) {
            markFailure(event, attempts, errorName(ex));
        }
        repository.save(event);
    }

    private void markFailure(OutboxEvent event, int attempts, String error) {
        String truncated = error.length() > MAX_ERROR_LENGTH ? error.substring(0, MAX_ERROR_LENGTH) : error;
        Instant now = Instant.now();
        event.setLastError(truncated);
        event.setUpdatedAt(now);
        if (attempts >= maxAttempts) {
            event.setStatus(OutboxStatus.FAILED);
            log.error("Outbox event failed permanently eventId={} type={} attempts={} error={}",
                    event.getEventId(), event.getEventType(), attempts, truncated);
        } else {
            event.setStatus(OutboxStatus.PENDING);
            event.setAvailableAt(now.plusMillis(backoffMillis(attempts)));
            log.warn("Outbox delivery failed eventId={} type={} attempts={} error={} retryAt={}",
                    event.getEventId(), event.getEventType(), attempts, truncated, event.getAvailableAt());
        }
    }

    private long backoffMillis(int attempts) {
        if (backoffBaseMs <= 0) {
            return 0;
        }
        long multiplier = 1L << Math.min(Math.max(attempts - 1, 0), 20);
        long delay = backoffBaseMs * multiplier;
        return Math.max(0, Math.min(backoffMaxMs, delay));
    }

    private static String errorName(Throwable throwable) {
        Throwable cause = throwable.getCause();
        return cause == null
                ? throwable.getClass().getSimpleName()
                : throwable.getClass().getSimpleName() + "/" + cause.getClass().getSimpleName();
    }
}
