package com.proactivecommerce.inventory.application;

import com.proactivecommerce.catalog.domain.ProductVariant;
import com.proactivecommerce.common.api.ApiErrorCode;
import com.proactivecommerce.common.api.ApiException;
import com.proactivecommerce.common.api.CursorCodec;
import com.proactivecommerce.common.api.CursorPage;
import com.proactivecommerce.common.api.PageQuery;
import com.proactivecommerce.inventory.api.dto.InventoryItemResponse;
import com.proactivecommerce.inventory.infrastructure.InventoryVariantRepository;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.UUID;
import org.springframework.data.domain.PageRequest;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

@Service
@Transactional(readOnly = true)
public class InventoryQueryService {

    private final InventoryVariantRepository variantRepository;

    public InventoryQueryService(InventoryVariantRepository variantRepository) {
        this.variantRepository = variantRepository;
    }

    public CursorPage<InventoryItemResponse> listInventory(UUID merchantId, Integer limit, String cursor) {
        PageQuery page = PageQuery.of(limit, cursor);
        String skuCursor = decodeCursor(page.cursor());
        List<ProductVariant> results = variantRepository.findPageByMerchant(
                merchantId, skuCursor, PageRequest.of(0, page.limit() + 1));
        boolean hasMore = results.size() > page.limit();
        List<ProductVariant> pageVariants = hasMore ? results.subList(0, page.limit()) : results;
        List<InventoryItemResponse> items = pageVariants.stream()
                .map(variant -> new InventoryItemResponse(
                        variant.getId(),
                        variant.getProduct().getId(),
                        variant.getProduct().getTitle(),
                        variant.getSku(),
                        variant.getTitle(),
                        variant.getAttributes() == null
                                ? java.util.Map.of()
                                : new LinkedHashMap<>(variant.getAttributes()),
                        variant.getPriceMinor(),
                        variant.getCurrency(),
                        variant.getAvailableQty(),
                        variant.getSafetyStock(),
                        variant.getStatus().name(),
                        variant.getVersion()))
                .toList();
        String nextCursor = hasMore
                ? CursorCodec.encode(pageVariants.get(pageVariants.size() - 1).getSku())
                : null;
        return CursorPage.of(items, nextCursor);
    }

    public long countLowStock(UUID merchantId) {
        return variantRepository.countLowStock(merchantId);
    }

    private static String decodeCursor(String cursor) {
        String decoded = CursorCodec.decode(cursor);
        if (decoded == null) {
            return "";
        }
        if (decoded.isBlank()) {
            throw new ApiException(ApiErrorCode.VALIDATION_FAILED, "cursor 无效");
        }
        return decoded;
    }
}
