package com.proactivecommerce.catalog.application;

import com.proactivecommerce.catalog.domain.Product;
import com.proactivecommerce.catalog.domain.ProductVariant;
import com.proactivecommerce.catalog.infrastructure.ProductRepository;
import com.proactivecommerce.catalog.infrastructure.ProductVariantRepository;
import com.proactivecommerce.common.api.ApiErrorCode;
import com.proactivecommerce.common.api.ApiException;
import java.util.Collection;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.UUID;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

/**
 * Cross-module read service used by later cart/order tasks.
 */
@Service
@Transactional(readOnly = true)
public class CatalogLookupService {

    private final ProductVariantRepository variantRepository;
    private final ProductRepository productRepository;

    public CatalogLookupService(ProductVariantRepository variantRepository,
            ProductRepository productRepository) {
        this.variantRepository = variantRepository;
        this.productRepository = productRepository;
    }

    public VariantSnapshot getVariant(UUID variantId) {
        return variantRepository.findById(variantId)
                .map(CatalogLookupService::toSnapshot)
                .orElseThrow(() -> new ApiException(ApiErrorCode.NOT_FOUND, "商品规格不存在"));
    }

    public List<VariantSnapshot> getVariants(Collection<UUID> variantIds) {
        if (variantIds == null || variantIds.isEmpty()) {
            return List.of();
        }
        return variantRepository.findAllById(variantIds).stream()
                .map(CatalogLookupService::toSnapshot)
                .toList();
    }

    public UUID getProductMerchantId(UUID productId) {
        return productRepository.findById(productId)
                .map(product -> product.getMerchant().getId())
                .orElseThrow(() -> new ApiException(ApiErrorCode.NOT_FOUND, "商品不存在"));
    }

    public ProductAdminSnapshot getProductForAdmin(UUID merchantId, UUID productId) {
        Product product = productRepository.findById(productId)
                .orElseThrow(() -> new ApiException(ApiErrorCode.NOT_FOUND, "商品不存在"));
        if (!product.getMerchant().getId().equals(merchantId)) {
            throw new ApiException(ApiErrorCode.NOT_FOUND, "商品不存在");
        }
        return new ProductAdminSnapshot(
                product.getId(),
                product.getMerchant().getId(),
                product.getTitle(),
                product.getDescription(),
                product.getCategory(),
                product.getAttributes() == null
                        ? Map.of()
                        : new LinkedHashMap<>(product.getAttributes()),
                product.getStatus(),
                product.getVersion());
    }

    public VariantSnapshot getVariantForAdmin(UUID merchantId, UUID variantId) {
        VariantSnapshot variant = getVariant(variantId);
        if (!variant.merchantId().equals(merchantId)) {
            throw new ApiException(ApiErrorCode.NOT_FOUND, "商品规格不存在");
        }
        return variant;
    }

    private static VariantSnapshot toSnapshot(ProductVariant variant) {
        Product product = variant.getProduct();
        return new VariantSnapshot(
                variant.getId(),
                product.getId(),
                product.getMerchant().getId(),
                variant.getSku(),
                product.getTitle(),
                variant.getTitle(),
                variant.getAttributes() == null
                        ? Map.of()
                        : new LinkedHashMap<>(variant.getAttributes()),
                firstImageKey(product),
                variant.getPriceMinor(),
                variant.getCurrency(),
                variant.getAvailableQty(),
                variant.getSafetyStock(),
                product.getStatus(),
                variant.getStatus(),
                variant.getVersion());
    }

    private static String firstImageKey(Product product) {
        if (product.getImages() == null || product.getImages().isEmpty()) {
            return null;
        }
        Map<String, Object> first = product.getImages().get(0);
        if (first == null) {
            return null;
        }
        Object key = first.get("key");
        return key instanceof String stringKey ? stringKey : null;
    }
}
