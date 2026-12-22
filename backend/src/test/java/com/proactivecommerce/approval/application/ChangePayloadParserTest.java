package com.proactivecommerce.approval.application;

import static org.assertj.core.api.Assertions.assertThat;
import static org.junit.jupiter.api.Assertions.assertThrows;

import com.proactivecommerce.approval.domain.ChangeType;
import com.proactivecommerce.catalog.domain.ProductStatus;
import com.proactivecommerce.common.api.ApiErrorCode;
import com.proactivecommerce.common.api.ApiException;
import com.proactivecommerce.promotion.application.PromotionRuleValidator;
import com.proactivecommerce.promotion.domain.MarketingItemKind;
import com.proactivecommerce.promotion.domain.MarketingItemStatus;
import java.time.Instant;
import java.util.HashMap;
import java.util.Map;
import org.junit.jupiter.api.Test;

class ChangePayloadParserTest {

    private final ChangePayloadParser parser = new ChangePayloadParser(new PromotionRuleValidator());

    @Test
    void parsesAllFiveStrictPayloads() {
        ChangePayload product = parser.parse(ChangeType.PRODUCT_UPDATE, Map.of(
                "title", " 新标题 ", "description", "新描述", "category", "家居",
                "attributes", Map.of("color", "白色"), "status", "ACTIVE"));
        assertThat(product).isInstanceOf(ChangePayload.ProductUpdate.class);
        ChangePayload.ProductUpdate productUpdate = (ChangePayload.ProductUpdate) product;
        assertThat(productUpdate.title()).isEqualTo("新标题");
        assertThat(productUpdate.status()).isEqualTo(ProductStatus.ACTIVE);

        ChangePayload price = parser.parse(ChangeType.VARIANT_PRICE_UPDATE, Map.of(
                "priceMinor", 12345, "currency", "CNY"));
        assertThat(price).isEqualTo(new ChangePayload.VariantPrice(12345, "CNY"));

        ChangePayload inventory = parser.parse(ChangeType.INVENTORY_ADJUST, Map.of(
                "availableQty", 7, "safetyStock", 2));
        assertThat(inventory).isEqualTo(new ChangePayload.InventoryAdjust(7, 2));

        ChangePayload promotion = parser.parse(ChangeType.PROMOTION_UPSERT, Map.of(
                "name", " 新促销 ",
                "status", "ACTIVE",
                "startsAt", "2026-12-22T08:00:00Z",
                "endsAt", "2026-12-23T08:00:00Z",
                "rule", Map.of("type", "FIXED_AMOUNT_OFF", "amountOffMinor", 1000),
                "content", Map.of("title", "促销文案")));
        ChangePayload.MarketingUpsert promotionUpsert = (ChangePayload.MarketingUpsert) promotion;
        assertThat(promotionUpsert.kind()).isEqualTo(MarketingItemKind.PROMOTION);
        assertThat(promotionUpsert.name()).isEqualTo("新促销");
        assertThat(promotionUpsert.status()).isEqualTo(MarketingItemStatus.ACTIVE);
        assertThat(promotionUpsert.startsAt()).isEqualTo(Instant.parse("2026-12-22T08:00:00Z"));
        assertThat(promotionUpsert.rule()).containsEntry("type", "FIXED_AMOUNT_OFF");

        ChangePayload campaign = parser.parse(ChangeType.CAMPAIGN_UPSERT, Map.of(
                "name", "新活动", "status", "DRAFT",
                "content", Map.of("headline", "标题")));
        ChangePayload.MarketingUpsert campaignUpsert = (ChangePayload.MarketingUpsert) campaign;
        assertThat(campaignUpsert.kind()).isEqualTo(MarketingItemKind.CAMPAIGN);
        assertThat(campaignUpsert.rule()).isEmpty();
    }

    @Test
    void rejectsUnknownMissingAndOutOfRangeFields() {
        assertInvalid(ChangeType.PRODUCT_UPDATE, Map.of("title", "x", "unknown", 1));
        assertInvalid(ChangeType.PRODUCT_UPDATE, Map.of());
        assertInvalid(ChangeType.PRODUCT_UPDATE, Map.of("status", "BROKEN"));
        assertInvalid(ChangeType.PRODUCT_UPDATE, Map.of("title", " "));

        assertInvalid(ChangeType.VARIANT_PRICE_UPDATE, Map.of("priceMinor", 100));
        assertInvalid(ChangeType.VARIANT_PRICE_UPDATE, Map.of("priceMinor", 100, "currency", "cny"));
        assertInvalid(ChangeType.VARIANT_PRICE_UPDATE, Map.of("priceMinor", -1, "currency", "CNY"));

        assertInvalid(ChangeType.INVENTORY_ADJUST, Map.of());
        assertInvalid(ChangeType.INVENTORY_ADJUST, Map.of("availableQty", -1));

        assertInvalid(ChangeType.PROMOTION_UPSERT, Map.of(
                "name", "促销", "status", "ACTIVE",
                "rule", Map.of("type", "PERCENT_OFF", "percentOff", 200),
                "content", Map.of()));
        assertInvalid(ChangeType.PROMOTION_UPSERT, Map.of(
                "name", "促销", "status", "ACTIVE", "content", Map.of()));
        assertInvalid(ChangeType.CAMPAIGN_UPSERT, Map.of(
                "name", "活动", "status", "ACTIVE",
                "rule", Map.of("type", "PERCENT_OFF", "percentOff", 10),
                "content", Map.of()));

        Map<String, Object> fractional = new HashMap<>();
        fractional.put("type", "PERCENT_OFF");
        fractional.put("percentOff", 10.5);
        assertThat(assertThrows(ApiException.class, () -> new PromotionRuleValidator().validate(fractional))
                .getCode()).isEqualTo(ApiErrorCode.VALIDATION_FAILED);
    }

    @Test
    void rejectsInvalidMarketingTimes() {
        assertInvalid(ChangeType.PROMOTION_UPSERT, Map.of(
                "name", "促销", "status", "ACTIVE",
                "startsAt", "2026-12-22T08:00:00Z",
                "endsAt", "2026-12-22T08:00:00Z",
                "rule", Map.of("type", "FIXED_AMOUNT_OFF", "amountOffMinor", 1000),
                "content", Map.of()));
        assertInvalid(ChangeType.PROMOTION_UPSERT, Map.of(
                "name", "促销", "status", "ACTIVE",
                "startsAt", "not-a-time",
                "rule", Map.of("type", "FIXED_AMOUNT_OFF", "amountOffMinor", 1000),
                "content", Map.of()));
    }

    private void assertInvalid(ChangeType type, Map<String, Object> payload) {
        ApiException ex = assertThrows(ApiException.class, () -> parser.parse(type, payload));
        assertThat(ex.getCode()).isEqualTo(ApiErrorCode.VALIDATION_FAILED);
    }
}
