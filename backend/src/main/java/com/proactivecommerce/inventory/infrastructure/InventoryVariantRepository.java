package com.proactivecommerce.inventory.infrastructure;

import com.proactivecommerce.catalog.domain.ProductVariant;
import jakarta.persistence.LockModeType;
import java.util.List;
import java.util.Optional;
import java.util.UUID;
import org.springframework.data.domain.Pageable;
import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.data.jpa.repository.Lock;
import org.springframework.data.jpa.repository.Query;
import org.springframework.data.repository.query.Param;

public interface InventoryVariantRepository extends JpaRepository<ProductVariant, UUID> {

    @Lock(LockModeType.PESSIMISTIC_WRITE)
    @Query("select v from ProductVariant v where v.id = :variantId")
    Optional<ProductVariant> findByIdForUpdate(@Param("variantId") UUID variantId);

    @Query("""
            select v from ProductVariant v join fetch v.product p
            where p.merchant.id = :merchantId
              and v.sku > :cursorSku
            order by v.sku asc
            """)
    List<ProductVariant> findPageByMerchant(@Param("merchantId") UUID merchantId,
            @Param("cursorSku") String cursorSku,
            Pageable pageable);

    @Query("""
            select count(v) from ProductVariant v
            where v.product.merchant.id = :merchantId
              and v.availableQty <= v.safetyStock
            """)
    long countLowStock(@Param("merchantId") UUID merchantId);
}
