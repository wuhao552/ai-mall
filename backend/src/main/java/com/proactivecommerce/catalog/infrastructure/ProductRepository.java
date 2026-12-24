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

// ########################################################################
// 商品数据访问接口：ProductRepository
// 调用关系：InternalCatalogController -> CatalogService -> ProductRepository
// 查询方式：@Query 使用 JPQL 描述业务查询，JpaRepository 提供基础读写方法
// 数据边界：本层返回持久层实体，响应 DTO 由上层应用服务负责组装
// ########################################################################
public interface ProductRepository extends JpaRepository<Product, UUID> {

    /**
     * 消费者商品搜索：只查询 ACTIVE 商品，且商品至少有一个有库存的 ACTIVE 规格。
     *
     * <p>这里写的是 JPQL（面向 Java 实体 Product 的查询），Spring Data JPA 会将其转换为 SQL。
     * 下面四个业务条件分别对应：
     * 1. 商品状态有效，并且至少一个规格可售且有货；
     * 2. 有搜索词时匹配标题或描述；
     * 3. 有分类时匹配分类；
     * 4. 有游标时只取下一页数据。
     *
     * <p>调用位置：CatalogService.searchConsumerProducts 中的 productRepository.searchSellable。
     * Pageable 由调用方传入，用于限制每次返回条数。
     */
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
