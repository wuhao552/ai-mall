package com.proactivecommerce.catalog.infrastructure;

import com.proactivecommerce.catalog.domain.Product;
import com.proactivecommerce.catalog.domain.ProductStatus;
import com.proactivecommerce.catalog.domain.VariantStatus;
import jakarta.persistence.LockModeType;
import java.util.List;
import java.util.Optional;
import java.util.UUID;
import org.springframework.data.domain.Pageable;
import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.data.jpa.repository.Lock;
import org.springframework.data.jpa.repository.Query;
import org.springframework.data.repository.query.Param;

public interface ProductRepository extends JpaRepository<Product, UUID> {

    @Query("""
            select p from Product p
            where p.status = :status
              and exists (
                  select v.id from ProductVariant v
                  where v.product = p and v.status = :variantStatus and v.availableQty > 0
              )
              and (:hasQuery = false
                   or locate(:queryText, lower(p.title)) > 0
                   or locate(:queryText, lower(p.description)) > 0)
              and (:hasCategory = false or p.category = :category)
              and (:cursorId is null or p.id < :cursorId)
            order by p.id desc
            """)
    List<Product> searchSellable(@Param("status") ProductStatus status,
            @Param("variantStatus") VariantStatus variantStatus,
            @Param("hasQuery") boolean hasQuery,
            @Param("queryText") String queryText,
            @Param("hasCategory") boolean hasCategory,
            @Param("category") String category,
            @Param("cursorId") UUID cursorId,
            Pageable pageable);

    @Query("""
            select distinct p.category from Product p
            where p.status = :status
              and exists (
                  select v.id from ProductVariant v
                  where v.product = p and v.status = :variantStatus and v.availableQty > 0
              )
            order by p.category
            """)
    List<String> findSellableCategories(@Param("status") ProductStatus status,
            @Param("variantStatus") VariantStatus variantStatus);

    @Query("""
            select p from Product p
            where p.merchant.id = :merchantId
              and (:hasStatus = false or p.status = :status)
              and (:hasQuery = false
                   or locate(:queryText, lower(p.title)) > 0
                   or locate(:queryText, lower(p.description)) > 0)
              and (:hasCategory = false or p.category = :category)
              and (:cursorId is null or p.id < :cursorId)
            order by p.id desc
            """)
    List<Product> searchForMerchant(@Param("merchantId") UUID merchantId,
            @Param("hasStatus") boolean hasStatus,
            @Param("status") ProductStatus status,
            @Param("hasQuery") boolean hasQuery,
            @Param("queryText") String queryText,
            @Param("hasCategory") boolean hasCategory,
            @Param("category") String category,
            @Param("cursorId") UUID cursorId,
            Pageable pageable);

    @Lock(LockModeType.PESSIMISTIC_WRITE)
    @Query("select p from Product p where p.id = :productId")
    Optional<Product> findByIdForUpdate(@Param("productId") UUID productId);
}
