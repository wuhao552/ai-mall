package com.proactivecommerce.order.infrastructure;

import com.proactivecommerce.order.domain.Order;
import com.proactivecommerce.order.domain.OrderStatus;
import java.time.Instant;
import java.util.List;
import java.util.Optional;
import java.util.UUID;
import org.springframework.data.domain.Pageable;
import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.data.jpa.repository.Query;
import org.springframework.data.repository.query.Param;

public interface OrderRepository extends JpaRepository<Order, UUID> {

    Optional<Order> findByIdempotencyKey(String idempotencyKey);

    Optional<Order> findByIdAndCustomerId(UUID id, UUID customerId);

    @Query("""
            select o from Order o
            where o.customerId = :customerId
            order by o.createdAt desc, o.id desc
            """)
    List<Order> findFirstPage(@Param("customerId") UUID customerId, Pageable pageable);

    @Query("""
            select o from Order o
            where o.customerId = :customerId
              and (o.createdAt < :createdAt or (o.createdAt = :createdAt and o.id < :id))
            order by o.createdAt desc, o.id desc
            """)
    List<Order> findPageAfter(@Param("customerId") UUID customerId,
            @Param("createdAt") Instant createdAt,
            @Param("id") UUID id,
            Pageable pageable);

    @Query("""
            select o from Order o
            where o.merchantId = :merchantId
              and o.status = :status
              and o.createdAt >= :from
              and o.createdAt < :to
            order by o.createdAt asc, o.id asc
            """)
    List<Order> findForMerchantInRange(@Param("merchantId") UUID merchantId,
            @Param("status") OrderStatus status,
            @Param("from") Instant from,
            @Param("to") Instant to);
}
