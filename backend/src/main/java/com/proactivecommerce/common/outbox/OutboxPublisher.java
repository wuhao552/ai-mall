package com.proactivecommerce.common.outbox;

import java.time.Instant;
import java.util.List;
import java.util.UUID;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.data.domain.PageRequest;
import org.springframework.scheduling.annotation.Scheduled;
import org.springframework.stereotype.Component;

@Component
public class OutboxPublisher {

    private static final Logger log = LoggerFactory.getLogger(OutboxPublisher.class);

    private final OutboxEventRepository repository;
    private final OutboxDeliveryService deliveryService;
    private final int batchSize;

    public OutboxPublisher(OutboxEventRepository repository,
            OutboxDeliveryService deliveryService,
            @Value("${app.outbox.batch-size:20}") int batchSize) {
        this.repository = repository;
        this.deliveryService = deliveryService;
        this.batchSize = Math.max(1, batchSize);
    }

    @Scheduled(fixedDelayString = "${app.outbox.poll-interval-ms:5000}",
            initialDelayString = "${app.outbox.initial-delay-ms:5000}")
    public void scheduledPoll() {
        pollOnce();
    }

    /**
     * Claims and delivers one batch. Also called directly by integration tests
     * while the scheduled trigger is configured with a long delay.
     */
    public int pollOnce() {
        List<UUID> eventIds = repository.findDeliverableIds(
                OutboxStatus.PENDING, Instant.now(), PageRequest.of(0, batchSize));
        int processed = 0;
        for (UUID eventId : eventIds) {
            try {
                deliveryService.deliver(eventId);
                processed++;
            } catch (RuntimeException ex) {
                log.error("Outbox polling could not process eventId={}", eventId, ex);
            }
        }
        return processed;
    }
}
