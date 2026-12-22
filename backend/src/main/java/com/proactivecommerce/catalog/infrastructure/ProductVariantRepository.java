package com.proactivecommerce.catalog.infrastructure;

import com.proactivecommerce.catalog.domain.ProductVariant;
import com.proactivecommerce.catalog.domain.VariantStatus;
import java.util.Collection;
import java.util.List;
import java.util.UUID;
import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.data.jpa.repository.Query;
import org.springframework.data.repository.query.Param;

public interface ProductVariantRepository extends JpaRepository<ProductVariant, UUID> {

    @Query("""
            select v from ProductVariant v
            where v.product.id = :productId and v.status = :status
            order by v.sku asc
            """)
    List<ProductVariant> findByProductIdAndStatus(@Param("productId") UUID productId,
            @Param("status") VariantStatus status);

    @Query("""
            select v from ProductVariant v
            where v.product.id in :productIds and v.status = :status
            order by v.sku asc
            """)
    List<ProductVariant> findByProductIdsAndStatus(@Param("productIds") Collection<UUID> productIds,
            @Param("status") VariantStatus status);

    @Query("""
            select v from ProductVariant v
            where v.product.id in :productIds
            order by v.sku asc
            """)
    List<ProductVariant> findByProductIds(@Param("productIds") Collection<UUID> productIds);
}
