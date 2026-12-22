package com.proactivecommerce.common.outbox;

import java.time.Instant;
import java.util.List;
import java.util.Optional;
import java.util.UUID;
import org.springframework.data.domain.Pageable;
import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.data.jpa.repository.Query;
import org.springframework.data.repository.query.Param;

public interface OutboxEventRepository extends JpaRepository<OutboxEvent, UUID> {

    @Query("""
            select e.eventId from OutboxEvent e
            where e.status = :status and e.availableAt <= :now
            order by e.availableAt asc, e.eventId asc
            """)
    List<UUID> findDeliverableIds(@Param("status") OutboxStatus status,
            @Param("now") Instant now,
            Pageable pageable);

    @Query(value = """
            SELECT * FROM events
            WHERE event_id = :eventId
              AND status = 'PENDING'
              AND available_at <= :now
            FOR UPDATE SKIP LOCKED
            """, nativeQuery = true)
    Optional<OutboxEvent> lockDeliverable(@Param("eventId") UUID eventId, @Param("now") Instant now);
}
