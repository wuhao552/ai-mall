package com.proactivecommerce.approval.application;

import com.proactivecommerce.approval.api.dto.ChangeDiffItem;
import com.proactivecommerce.approval.domain.StagedChange;
import com.proactivecommerce.catalog.application.CatalogLookupService;
import com.proactivecommerce.catalog.application.ProductAdminSnapshot;
import com.proactivecommerce.catalog.application.VariantSnapshot;
import com.proactivecommerce.common.api.ApiErrorCode;
import com.proactivecommerce.common.api.ApiException;
import com.proactivecommerce.promotion.application.PromotionService;
import com.proactivecommerce.promotion.domain.MarketingItem;
import com.proactivecommerce.promotion.domain.MarketingItemKind;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Objects;
import org.springframework.stereotype.Component;

/**
 * Builds the pending-change preview: the current target snapshot plus a
 * minimal field-level diff against the validated proposed payload.
 */
@Component
public class StagedChangePreviewBuilder {

    private final ChangePayloadParser payloadParser;
    private final CatalogLookupService catalogLookupService;
    private final PromotionService promotionService;

    public StagedChangePreviewBuilder(ChangePayloadParser payloadParser,
            CatalogLookupService catalogLookupService,
            PromotionService promotionService) {
        this.payloadParser = payloadParser;
        this.catalogLookupService = catalogLookupService;
        this.promotionService = promotionService;
    }

    public StagedChangePreview build(StagedChange change) {
        ChangePayload payload = payloadParser.parse(change.getChangeType(), change.getProposedPayload());
        return switch (change.getChangeType()) {
            case PRODUCT_UPDATE -> productPreview(change, (ChangePayload.ProductUpdate) payload);
            case VARIANT_PRICE_UPDATE -> variantPricePreview(change, (ChangePayload.VariantPrice) payload);
            case INVENTORY_ADJUST -> inventoryPreview(change, (ChangePayload.InventoryAdjust) payload);
            case PROMOTION_UPSERT, CAMPAIGN_UPSERT ->
                    marketingPreview(change, (ChangePayload.MarketingUpsert) payload);
        };
    }

    private StagedChangePreview productPreview(StagedChange change, ChangePayload.ProductUpdate payload) {
        ProductAdminSnapshot current = null;
        try {
            current = catalogLookupService.getProductForAdmin(change.getMerchantId(), change.getTargetId());
        } catch (ApiException ex) {
            if (ex.getCode() != ApiErrorCode.NOT_FOUND) {
                throw ex;
            }
        }
        Map<String, Object> snapshot = null;
        if (current != null) {
            snapshot = new LinkedHashMap<>();
            snapshot.put("productId", current.productId());
            snapshot.put("title", current.title());
            snapshot.put("description", current.description());
            snapshot.put("category", current.category());
            snapshot.put("attributes", new LinkedHashMap<>(current.attributes()));
            snapshot.put("status", current.status());
            snapshot.put("version", current.version());
        }
        boolean missing = current == null;
        List<ChangeDiffItem> diff = new ArrayList<>();
        if (payload.title() != null) {
            addDiff(diff, "title", current == null ? null : current.title(), payload.title(), missing);
        }
        if (payload.description() != null) {
            addDiff(diff, "description", current == null ? null : current.description(),
                    payload.description(), missing);
        }
        if (payload.category() != null) {
            addDiff(diff, "category", current == null ? null : current.category(),
                    payload.category(), missing);
        }
        if (payload.attributes() != null) {
            addDiff(diff, "attributes", current == null ? null : current.attributes(),
                    payload.attributes(), missing);
        }
        if (payload.status() != null) {
            addDiff(diff, "status", current == null ? null : current.status(), payload.status(), missing);
        }
        return new StagedChangePreview(snapshot, diff);
    }

    private StagedChangePreview variantPricePreview(StagedChange change, ChangePayload.VariantPrice payload) {
        VariantSnapshot current = loadVariant(change);
        Map<String, Object> snapshot = null;
        if (current != null) {
            snapshot = new LinkedHashMap<>();
            snapshot.put("variantId", current.variantId());
            snapshot.put("productId", current.productId());
            snapshot.put("sku", current.sku());
            snapshot.put("productTitle", current.productTitle());
            snapshot.put("variantTitle", current.variantTitle());
            snapshot.put("priceMinor", current.priceMinor());
            snapshot.put("currency", current.currency());
            snapshot.put("version", current.variantVersion());
        }
        boolean missing = current == null;
        List<ChangeDiffItem> diff = new ArrayList<>();
        addDiff(diff, "priceMinor", current == null ? null : current.priceMinor(),
                payload.priceMinor(), missing);
        addDiff(diff, "currency", current == null ? null : current.currency(),
                payload.currency(), missing);
        return new StagedChangePreview(snapshot, diff);
    }

    private StagedChangePreview inventoryPreview(StagedChange change, ChangePayload.InventoryAdjust payload) {
        VariantSnapshot current = loadVariant(change);
        Map<String, Object> snapshot = null;
        if (current != null) {
            snapshot = new LinkedHashMap<>();
            snapshot.put("variantId", current.variantId());
            snapshot.put("productId", current.productId());
            snapshot.put("sku", current.sku());
            snapshot.put("productTitle", current.productTitle());
            snapshot.put("variantTitle", current.variantTitle());
            snapshot.put("availableQty", current.availableQty());
            snapshot.put("safetyStock", current.safetyStock());
            snapshot.put("version", current.variantVersion());
        }
        boolean missing = current == null;
        List<ChangeDiffItem> diff = new ArrayList<>();
        if (payload.availableQty() != null) {
            addDiff(diff, "availableQty", current == null ? null : current.availableQty(),
                    payload.availableQty(), missing);
        }
        if (payload.safetyStock() != null) {
            addDiff(diff, "safetyStock", current == null ? null : current.safetyStock(),
                    payload.safetyStock(), missing);
        }
        return new StagedChangePreview(snapshot, diff);
    }

    private StagedChangePreview marketingPreview(StagedChange change, ChangePayload.MarketingUpsert payload) {
        MarketingItem current = change.getTargetId() == null
                ? null
                : promotionService.findById(change.getMerchantId(), change.getTargetId()).orElse(null);
        Map<String, Object> snapshot = null;
        Object currentRule = null;
        if (current != null) {
            snapshot = new LinkedHashMap<>();
            snapshot.put("marketingItemId", current.getId());
            snapshot.put("kind", current.getKind());
            snapshot.put("name", current.getName());
            snapshot.put("status", current.getStatus());
            snapshot.put("startsAt", current.getStartsAt());
            snapshot.put("endsAt", current.getEndsAt());
            snapshot.put("rule", new LinkedHashMap<>(current.getRule()));
            snapshot.put("content", new LinkedHashMap<>(current.getContent()));
            snapshot.put("version", current.getVersion());
            currentRule = current.getRule();
            if (payload.kind() == MarketingItemKind.PROMOTION) {
                try {
                    currentRule = promotionService.validateRule(current.getRule());
                } catch (ApiException ignored) {
                    // keep the stored rule for the preview if it is legacy-invalid
                }
            }
        }
        boolean missing = current == null;
        List<ChangeDiffItem> diff = new ArrayList<>();
        addDiff(diff, "name", current == null ? null : current.getName(), payload.name(), missing);
        addDiff(diff, "status", current == null ? null : current.getStatus(), payload.status(), missing);
        addDiff(diff, "startsAt", current == null ? null : current.getStartsAt(), payload.startsAt(), missing);
        addDiff(diff, "endsAt", current == null ? null : current.getEndsAt(), payload.endsAt(), missing);
        addDiff(diff, "rule", currentRule, payload.rule(), missing);
        addDiff(diff, "content", current == null ? null : current.getContent(), payload.content(), missing);
        return new StagedChangePreview(snapshot, diff);
    }

    private VariantSnapshot loadVariant(StagedChange change) {
        try {
            return catalogLookupService.getVariantForAdmin(change.getMerchantId(), change.getTargetId());
        } catch (ApiException ex) {
            if (ex.getCode() == ApiErrorCode.NOT_FOUND) {
                return null;
            }
            throw ex;
        }
    }

    private static void addDiff(List<ChangeDiffItem> diff, String field, Object current,
            Object proposed, boolean targetMissing) {
        if (targetMissing) {
            if (proposed != null) {
                diff.add(new ChangeDiffItem(field, null, proposed));
            }
        } else if (!Objects.equals(current, proposed)) {
            diff.add(new ChangeDiffItem(field, current, proposed));
        }
    }
}
