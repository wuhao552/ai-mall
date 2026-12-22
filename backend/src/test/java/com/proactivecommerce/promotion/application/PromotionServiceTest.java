package com.proactivecommerce.promotion.application;

import static org.assertj.core.api.Assertions.assertThat;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.when;

import com.proactivecommerce.promotion.domain.MarketingItem;
import com.proactivecommerce.promotion.domain.MarketingItemKind;
import com.proactivecommerce.promotion.domain.MarketingItemStatus;
import com.proactivecommerce.promotion.infrastructure.MarketingItemRepository;
import java.time.Instant;
import java.time.temporal.ChronoUnit;
import java.util.List;
import java.util.Map;
import java.util.Optional;
import java.util.UUID;
import org.junit.jupiter.api.Test;

class PromotionServiceTest {

    private static final Instant NOW = Instant.parse("2026-12-22T08:00:00Z");

    @Test
    void selectsLargestDiscountThenEarlierEndThenSmallerId() {
        MarketingItemRepository repository = mock(MarketingItemRepository.class);
        PromotionService service = new PromotionService(repository, new PromotionRuleValidator());
        UUID merchantId = UUID.randomUUID();
        MarketingItem highId = item("00000000-0000-4000-8000-000000000002", 1000, NOW.plus(1, ChronoUnit.DAYS));
        MarketingItem lowId = item("00000000-0000-4000-8000-000000000001", 1000, NOW.plus(1, ChronoUnit.DAYS));
        MarketingItem laterEnd = item("00000000-0000-4000-8000-000000000000", 1000, NOW.plus(2, ChronoUnit.DAYS));
        when(repository.findByMerchantIdAndKindAndStatus(
                merchantId, MarketingItemKind.PROMOTION, MarketingItemStatus.ACTIVE))
                .thenReturn(List.of(highId, lowId, laterEnd));

        Optional<AppliedPromotion> selected = service.chooseBestPromotion(merchantId, 10000, NOW);

        assertThat(selected).isPresent();
        assertThat(selected.get().promotionId()).isEqualTo(lowId.getId());
        assertThat(selected.get().discountMinor()).isEqualTo(1000);
    }

    @Test
    void respectsWindowMinimumSubtotalAndUsesFloorRounding() {
        MarketingItemRepository repository = mock(MarketingItemRepository.class);
        PromotionService service = new PromotionService(repository, new PromotionRuleValidator());
        UUID merchantId = UUID.randomUUID();
        MarketingItem expired = item(UUID.randomUUID(), Map.of(
                "type", "FIXED_AMOUNT_OFF", "amountOffMinor", 9000), NOW.minus(2, ChronoUnit.DAYS),
                NOW.minus(1, ChronoUnit.DAYS));
        MarketingItem notStarted = item(UUID.randomUUID(), Map.of(
                "type", "FIXED_AMOUNT_OFF", "amountOffMinor", 9000), NOW.plus(1, ChronoUnit.DAYS),
                NOW.plus(2, ChronoUnit.DAYS));
        MarketingItem minNotMet = item(UUID.randomUUID(), Map.of(
                "type", "FIXED_AMOUNT_OFF", "amountOffMinor", 9000, "minSubtotalMinor", 20000),
                NOW.minus(1, ChronoUnit.DAYS), NOW.plus(2, ChronoUnit.DAYS));
        MarketingItem percent = item(UUID.randomUUID(), Map.of(
                "type", "PERCENT_OFF", "percentOff", 10),
                NOW.minus(1, ChronoUnit.DAYS), NOW.plus(3, ChronoUnit.DAYS));
        when(repository.findByMerchantIdAndKindAndStatus(
                merchantId, MarketingItemKind.PROMOTION, MarketingItemStatus.ACTIVE))
                .thenReturn(List.of(expired, notStarted, minNotMet, percent));

        Optional<AppliedPromotion> selected = service.chooseBestPromotion(merchantId, 999, NOW);

        assertThat(selected).isPresent();
        assertThat(selected.get().promotionId()).isEqualTo(percent.getId());
        assertThat(selected.get().type()).isEqualTo("PERCENT_OFF");
        assertThat(selected.get().discountMinor()).isEqualTo(99);
    }

    @Test
    void returnsEmptyWhenNoPromotionApplies() {
        MarketingItemRepository repository = mock(MarketingItemRepository.class);
        PromotionService service = new PromotionService(repository, new PromotionRuleValidator());
        UUID merchantId = UUID.randomUUID();
        when(repository.findByMerchantIdAndKindAndStatus(
                merchantId, MarketingItemKind.PROMOTION, MarketingItemStatus.ACTIVE))
                .thenReturn(List.of(item(UUID.randomUUID(), Map.of(
                        "type", "FIXED_AMOUNT_OFF", "amountOffMinor", 9000,
                        "minSubtotalMinor", 20000),
                        NOW.minus(1, ChronoUnit.DAYS), NOW.plus(1, ChronoUnit.DAYS))));

        assertThat(service.chooseBestPromotion(merchantId, 19999, NOW)).isEmpty();
        assertThat(service.chooseBestPromotion(merchantId, 0, NOW)).isEmpty();
    }

    private static MarketingItem item(String id, long amountOffMinor, Instant endsAt) {
        return item(UUID.fromString(id), Map.of(
                "type", "FIXED_AMOUNT_OFF", "amountOffMinor", amountOffMinor), NOW.minus(1, ChronoUnit.DAYS), endsAt);
    }

    private static MarketingItem item(UUID id, long amountOffMinor, Instant endsAt) {
        return item(id, Map.of("type", "FIXED_AMOUNT_OFF", "amountOffMinor", amountOffMinor),
                NOW.minus(1, ChronoUnit.DAYS), endsAt);
    }

    private static MarketingItem item(UUID id, Map<String, Object> rule, Instant startsAt, Instant endsAt) {
        return new MarketingItem(id, UUID.randomUUID(), MarketingItemKind.PROMOTION, "促销",
                MarketingItemStatus.ACTIVE, startsAt, endsAt, rule, Map.of());
    }
}
