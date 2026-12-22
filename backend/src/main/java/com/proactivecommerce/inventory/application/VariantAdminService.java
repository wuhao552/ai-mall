package com.proactivecommerce.inventory.application;

import com.proactivecommerce.catalog.domain.ProductVariant;
import com.proactivecommerce.common.api.ApiErrorCode;
import com.proactivecommerce.common.api.ApiException;
import com.proactivecommerce.inventory.infrastructure.InventoryVariantRepository;
import java.util.UUID;
import java.util.regex.Pattern;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

/**
 * Version-checked variant price changes for the approval executor.
 */
@Service
public class VariantAdminService {

    private static final Pattern CURRENCY = Pattern.compile("^[A-Z]{3}$");

    private final InventoryVariantRepository variantRepository;

    public VariantAdminService(InventoryVariantRepository variantRepository) {
        this.variantRepository = variantRepository;
    }

    @Transactional
    public PriceChangeResult updatePrice(UUID merchantId, UUID variantId, int baseVersion,
            long priceMinor, String currency) {
        if (priceMinor < 0) {
            throw new ApiException(ApiErrorCode.VALIDATION_FAILED, "priceMinor 不能为负数");
        }
        if (currency == null || !CURRENCY.matcher(currency).matches()) {
            throw new ApiException(ApiErrorCode.VALIDATION_FAILED, "currency 必须是三位大写货币代码");
        }
        ProductVariant variant = variantRepository.findByIdForUpdate(variantId)
                .orElseThrow(VariantAdminService::variantNotFound);
        if (!variant.getProduct().getMerchant().getId().equals(merchantId)) {
            throw variantNotFound();
        }
        if (variant.getVersion() != baseVersion) {
            throw new ApiException(ApiErrorCode.STALE_TARGET_VERSION,
                    "规格版本已变化，请重新读取后再试");
        }

        long previousPriceMinor = variant.getPriceMinor();
        String previousCurrency = variant.getCurrency();
        int previousVersion = variant.getVersion();
        variant.setPriceMinor(priceMinor);
        variant.setCurrency(currency);
        variant.incrementVersion();
        return new PriceChangeResult(
                variant.getId(),
                variant.getProduct().getId(),
                merchantId,
                previousPriceMinor,
                variant.getPriceMinor(),
                previousCurrency,
                variant.getCurrency(),
                previousVersion,
                variant.getVersion());
    }

    private static ApiException variantNotFound() {
        return new ApiException(ApiErrorCode.NOT_FOUND, "商品规格不存在");
    }
}
