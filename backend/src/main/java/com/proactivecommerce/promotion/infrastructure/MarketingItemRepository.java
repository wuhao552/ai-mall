package com.proactivecommerce.promotion.infrastructure;

import com.proactivecommerce.promotion.domain.MarketingItem;
import com.proactivecommerce.promotion.domain.MarketingItemKind;
import com.proactivecommerce.promotion.domain.MarketingItemStatus;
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

public interface MarketingItemRepository extends JpaRepository<MarketingItem, UUID> {

    List<MarketingItem> findByMerchantIdAndKindAndStatus(UUID merchantId, MarketingItemKind kind,
            MarketingItemStatus status);

    List<MarketingItem> findByMerchantIdAndKindOrderByCreatedAtDescIdDesc(UUID merchantId,
            MarketingItemKind kind);

    Optional<MarketingItem> findByIdAndMerchantId(UUID id, UUID merchantId);

    @Lock(LockModeType.PESSIMISTIC_WRITE)
    @Query("select m from MarketingItem m where m.id = :id")
    Optional<MarketingItem> findByIdForUpdate(@Param("id") UUID id);

    @Query("""
            select m from MarketingItem m
            where m.merchantId = :merchantId and m.kind = :kind
            order by m.createdAt desc, m.id desc
            """)
    List<MarketingItem> findFirstPage(@Param("merchantId") UUID merchantId,
            @Param("kind") MarketingItemKind kind,
            Pageable pageable);

    @Query("""
            select m from MarketingItem m
            where m.merchantId = :merchantId
              and m.kind = :kind
              and (m.createdAt < :createdAt or (m.createdAt = :createdAt and m.id < :id))
            order by m.createdAt desc, m.id desc
            """)
    List<MarketingItem> findPageAfter(@Param("merchantId") UUID merchantId,
            @Param("kind") MarketingItemKind kind,
            @Param("createdAt") Instant createdAt,
            @Param("id") UUID id,
            Pageable pageable);
}
