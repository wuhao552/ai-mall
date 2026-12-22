package com.proactivecommerce.approval.infrastructure;

import com.proactivecommerce.approval.domain.StagedChange;
import com.proactivecommerce.approval.domain.StagedChangeStatus;
import jakarta.persistence.LockModeType;
import java.time.Instant;
import java.util.List;
import java.util.Optional;
import java.util.UUID;
import org.springframework.data.domain.Pageable;
import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.data.jpa.repository.Lock;
import org.springframework.data.jpa.repository.Query;
import org.springframework.data.repository.query.Param;

public interface StagedChangeRepository extends JpaRepository<StagedChange, UUID> {

    Optional<StagedChange> findByIdempotencyKey(String idempotencyKey);

    Optional<StagedChange> findByIdAndMerchantId(UUID id, UUID merchantId);

    @Lock(LockModeType.PESSIMISTIC_WRITE)
    @Query("select c from StagedChange c where c.id = :id")
    Optional<StagedChange> findByIdForUpdate(@Param("id") UUID id);

    long countByMerchantIdAndStatus(UUID merchantId, StagedChangeStatus status);

    @Query("""
            select c from StagedChange c
            where c.merchantId = :merchantId
            order by c.createdAt desc, c.id desc
            """)
    List<StagedChange> findFirstPage(@Param("merchantId") UUID merchantId, Pageable pageable);

    @Query("""
            select c from StagedChange c
            where c.merchantId = :merchantId and c.status = :status
            order by c.createdAt desc, c.id desc
            """)
    List<StagedChange> findFirstPageByStatus(@Param("merchantId") UUID merchantId,
            @Param("status") StagedChangeStatus status, Pageable pageable);

    @Query("""
            select c from StagedChange c
            where c.merchantId = :merchantId
              and (c.createdAt < :createdAt or (c.createdAt = :createdAt and c.id < :id))
            order by c.createdAt desc, c.id desc
            """)
    List<StagedChange> findPageAfter(@Param("merchantId") UUID merchantId,
            @Param("createdAt") Instant createdAt, @Param("id") UUID id, Pageable pageable);

    @Query("""
            select c from StagedChange c
            where c.merchantId = :merchantId
              and c.status = :status
              and (c.createdAt < :createdAt or (c.createdAt = :createdAt and c.id < :id))
            order by c.createdAt desc, c.id desc
            """)
    List<StagedChange> findPageAfterByStatus(@Param("merchantId") UUID merchantId,
            @Param("status") StagedChangeStatus status,
            @Param("createdAt") Instant createdAt, @Param("id") UUID id, Pageable pageable);
}
