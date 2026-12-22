package com.proactivecommerce.promotion.application;

import static org.assertj.core.api.Assertions.assertThat;
import static org.junit.jupiter.api.Assertions.assertThrows;

import com.proactivecommerce.common.api.ApiErrorCode;
import com.proactivecommerce.common.api.ApiException;
import com.proactivecommerce.promotion.domain.PromotionRule;
import java.util.HashMap;
import java.util.Map;
import org.junit.jupiter.api.Test;

class PromotionRuleValidatorTest {

    private final PromotionRuleValidator validator = new PromotionRuleValidator();

    @Test
    void validatesAndNormalizesPercentRule() {
        PromotionRule rule = validator.validate(Map.of(
                "type", "PERCENT_OFF",
                "percentOff", 10,
                "minSubtotalMinor", 1000,
                "maxDiscountMinor", 500));

        assertThat(rule).isInstanceOf(PromotionRule.PercentOff.class);
        assertThat(rule.type()).isEqualTo("PERCENT_OFF");
        assertThat(rule.discountFor(999)).isZero();
        assertThat(rule.discountFor(1000)).isEqualTo(100);
        assertThat(rule.discountFor(10000)).isEqualTo(500);
        assertThat(rule.toMap()).containsEntry("type", "PERCENT_OFF")
                .containsEntry("percentOff", 10)
                .containsEntry("minSubtotalMinor", 1000L)
                .containsEntry("maxDiscountMinor", 500L);
    }

    @Test
    void floorsPercentDiscountAndNeverExceedsSubtotal() {
        PromotionRule percent = validator.validate(Map.of("type", "PERCENT_OFF", "percentOff", 10));
        assertThat(percent.discountFor(999)).isEqualTo(99);
        assertThat(percent.discountFor(1001)).isEqualTo(100);

        PromotionRule fixed = validator.validate(Map.of(
                "type", "FIXED_AMOUNT_OFF", "amountOffMinor", 9000));
        assertThat(fixed.discountFor(1000)).isEqualTo(1000);
        assertThat(fixed.discountFor(20000)).isEqualTo(9000);
    }

    @Test
    void validatesFixedRuleAndOptionalMinimum() {
        PromotionRule rule = validator.validate(Map.of(
                "type", "FIXED_AMOUNT_OFF",
                "amountOffMinor", 3000,
                "minSubtotalMinor", 30000));

        assertThat(rule).isInstanceOf(PromotionRule.FixedAmountOff.class);
        assertThat(rule.discountFor(29999)).isZero();
        assertThat(rule.discountFor(30000)).isEqualTo(3000);
        assertThat(rule.toMap()).containsEntry("type", "FIXED_AMOUNT_OFF")
                .containsEntry("amountOffMinor", 3000L)
                .containsEntry("minSubtotalMinor", 30000L);
    }

    @Test
    void rejectsInvalidAndUnknownFields() {
        assertInvalid(Map.of("type", "PERCENT_OFF", "percentOff", 0));
        assertInvalid(Map.of("type", "PERCENT_OFF", "percentOff", 101));
        assertInvalid(Map.of("type", "PERCENT_OFF", "percentOff", 10, "unknown", 1));
        assertInvalid(Map.of("type", "FIXED_AMOUNT_OFF", "amountOffMinor", 0));
        assertInvalid(Map.of("type", "FIXED_AMOUNT_OFF", "amountOffMinor", 100, "maxDiscountMinor", 5));
        assertInvalid(Map.of("type", "FIXED_AMOUNT_OFF", "amountOffMinor", 100, "minSubtotalMinor", -1));

        Map<String, Object> fractional = new HashMap<>();
        fractional.put("type", "PERCENT_OFF");
        fractional.put("percentOff", 10.5);
        assertInvalid(fractional);
    }

    @Test
    void rejectsUnsupportedTypeAndMissingRule() {
        assertInvalid(Map.of("type", "BUY_ONE_GET_ONE"));
        assertInvalid(Map.of("type", "PERCENT_OFF"));
        assertInvalid(null);
    }

    private void assertInvalid(Map<String, Object> rule) {
        ApiException ex = assertThrows(ApiException.class, () -> validator.validate(rule));
        assertThat(ex.getCode()).isEqualTo(ApiErrorCode.VALIDATION_FAILED);
    }
}
