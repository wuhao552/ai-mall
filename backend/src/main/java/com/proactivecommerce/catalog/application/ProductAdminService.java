package com.proactivecommerce.catalog.application;

import com.proactivecommerce.catalog.domain.Product;
import com.proactivecommerce.catalog.infrastructure.ProductRepository;
import com.proactivecommerce.common.api.ApiErrorCode;
import com.proactivecommerce.common.api.ApiException;
import java.util.LinkedHashMap;
import java.util.Map;
import java.util.Objects;
import java.util.UUID;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

/**
 * Version-checked product metadata changes for the approval executor.
 *
 * <p>This service is intentionally not exposed through HTTP; T-09 calls it inside
 * the same transaction that applies an approved staged change.
 */
@Service
public class ProductAdminService {

    private final ProductRepository productRepository;

    public ProductAdminService(ProductRepository productRepository) {
        this.productRepository = productRepository;
    }

    @Transactional
    public ProductMetadataResult updateProduct(UUID merchantId, UUID productId, int baseVersion,
            ProductMetadataUpdate update) {
        Objects.requireNonNull(update, "update");
        Product product = productRepository.findByIdForUpdate(productId)
                .orElseThrow(ProductAdminService::productNotFound);
        if (!product.getMerchant().getId().equals(merchantId)) {
            throw productNotFound();
        }
        if (product.getVersion() != baseVersion) {
            throw new ApiException(ApiErrorCode.STALE_TARGET_VERSION,
                    "商品版本已变化，请重新读取后再试");
        }

        boolean changed = false;
        if (update.title() != null) {
            String title = update.title().trim();
            if (title.isEmpty()) {
                throw new ApiException(ApiErrorCode.VALIDATION_FAILED, "title 不能为空");
            }
            product.setTitle(title);
            changed = true;
        }
        if (update.description() != null) {
            product.setDescription(update.description());
            changed = true;
        }
        if (update.category() != null) {
            String category = update.category().trim();
            if (category.isEmpty()) {
                throw new ApiException(ApiErrorCode.VALIDATION_FAILED, "category 不能为空");
            }
            product.setCategory(category);
            changed = true;
        }
        if (update.attributes() != null) {
            product.setAttributes(update.attributes());
            changed = true;
        }
        if (update.status() != null) {
            product.setStatus(update.status());
            changed = true;
        }
        if (!changed) {
            throw new ApiException(ApiErrorCode.VALIDATION_FAILED, "至少需要修改一个商品字段");
        }

        int previousVersion = product.getVersion();
        product.incrementVersion();
        return new ProductMetadataResult(
                product.getId(),
                merchantId,
                previousVersion,
                product.getVersion(),
                product.getTitle(),
                product.getDescription(),
                product.getCategory(),
                new LinkedHashMap<>(product.getAttributes()),
                product.getStatus());
    }

    private static ApiException productNotFound() {
        return new ApiException(ApiErrorCode.NOT_FOUND, "商品不存在");
    }
}
