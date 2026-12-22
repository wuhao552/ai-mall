package com.proactivecommerce.inventory.application;

import com.proactivecommerce.catalog.domain.ProductStatus;
import com.proactivecommerce.catalog.domain.ProductVariant;
import com.proactivecommerce.catalog.domain.VariantStatus;
import com.proactivecommerce.common.api.ApiErrorCode;
import com.proactivecommerce.common.api.ApiException;
import com.proactivecommerce.inventory.infrastructure.InventoryVariantRepository;
import java.util.Objects;
import java.util.UUID;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

/**
 * Inventory mutations used by order confirmation and approved staged changes.
 */
@Service
public class InventoryService {

    private final InventoryVariantRepository variantRepository;

    public InventoryService(InventoryVariantRepository variantRepository) {
        this.variantRepository = variantRepository;
    }

    /**
     * Atomically removes stock for an order. The row lock serializes concurrent
     * buyers, so a variant with one remaining unit can only be sold once.
     */
    @Transactional
    public InventoryDeductionResult deduct(UUID merchantId, UUID variantId, int quantity) {
        if (quantity <= 0) {
            throw new ApiException(ApiErrorCode.VALIDATION_FAILED, "quantity 必须大于 0");
        }
        ProductVariant variant = variantRepository.findByIdForUpdate(variantId)
                .orElseThrow(InventoryService::variantNotFound);
        verifyMerchant(variant, merchantId);
        if (variant.getProduct().getStatus() != ProductStatus.ACTIVE
                || variant.getStatus() != VariantStatus.ACTIVE) {
            throw new ApiException(ApiErrorCode.CONFLICT, "商品当前不可售");
        }
        int previousQty = variant.getAvailableQty();
        if (previousQty < quantity) {
            throw new ApiException(ApiErrorCode.CONFLICT, "库存不足");
        }
        int newQty = previousQty - quantity;
        variant.setAvailableQty(newQty);
        boolean thresholdCrossed = previousQty > variant.getSafetyStock()
                && newQty <= variant.getSafetyStock();
        return new InventoryDeductionResult(
                variant.getId(),
                variant.getProduct().getId(),
                merchantId,
                previousQty,
                newQty,
                variant.getSafetyStock(),
                thresholdCrossed);
    }

    /**
     * Applies an absolute stock adjustment after checking the target version.
     */
    @Transactional
    public InventoryAdjustmentResult adjust(UUID merchantId, UUID variantId, int baseVersion,
            Integer availableQty, Integer safetyStock) {
        if (availableQty == null && safetyStock == null) {
            throw new ApiException(ApiErrorCode.VALIDATION_FAILED,
                    "availableQty 与 safetyStock 至少提供一个");
        }
        if (availableQty != null && availableQty < 0) {
            throw new ApiException(ApiErrorCode.VALIDATION_FAILED, "availableQty 不能为负数");
        }
        if (safetyStock != null && safetyStock < 0) {
            throw new ApiException(ApiErrorCode.VALIDATION_FAILED, "safetyStock 不能为负数");
        }
        ProductVariant variant = variantRepository.findByIdForUpdate(variantId)
                .orElseThrow(InventoryService::variantNotFound);
        verifyMerchant(variant, merchantId);
        if (variant.getVersion() != baseVersion) {
            throw new ApiException(ApiErrorCode.STALE_TARGET_VERSION,
                    "库存版本已变化，请重新读取后再试");
        }

        int previousAvailableQty = variant.getAvailableQty();
        int previousSafetyStock = variant.getSafetyStock();
        int previousVersion = variant.getVersion();
        if (availableQty != null) {
            variant.setAvailableQty(availableQty);
        }
        if (safetyStock != null) {
            variant.setSafetyStock(safetyStock);
        }
        variant.incrementVersion();
        return new InventoryAdjustmentResult(
                variant.getId(),
                variant.getProduct().getId(),
                merchantId,
                previousAvailableQty,
                variant.getAvailableQty(),
                previousSafetyStock,
                variant.getSafetyStock(),
                previousVersion,
                variant.getVersion());
    }

    private static void verifyMerchant(ProductVariant variant, UUID merchantId) {
        if (!variant.getProduct().getMerchant().getId().equals(merchantId)) {
            throw variantNotFound();
        }
    }

    private static ApiException variantNotFound() {
        return new ApiException(ApiErrorCode.NOT_FOUND, "商品规格不存在");
    }
}
