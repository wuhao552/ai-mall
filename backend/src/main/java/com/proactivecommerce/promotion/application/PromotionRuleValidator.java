package com.proactivecommerce.promotion.application;

import com.proactivecommerce.common.api.ApiException;
import com.proactivecommerce.common.api.FieldViolation;
import com.proactivecommerce.promotion.domain.PromotionRule;
import java.math.BigDecimal;
import java.math.BigInteger;
import java.util.List;
import java.util.Map;
import java.util.Set;
import org.springframework.stereotype.Component;

/**
 * Strict validator for promotion rule JSON. T-09 uses this before persisting an
 * approved PROMOTION_UPSERT change.
 */
@Component
public class PromotionRuleValidator {

    private static final Set<String> PERCENT_FIELDS =
            Set.of("type", "percentOff", "minSubtotalMinor", "maxDiscountMinor");
    private static final Set<String> FIXED_FIELDS =
            Set.of("type", "amountOffMinor", "minSubtotalMinor");

    public PromotionRule validate(Map<String, Object> rawRule) {
        if (rawRule == null) {
            throw invalid("rule", "规则不能为空");
        }
        Object typeValue = rawRule.get("type");
        if (!(typeValue instanceof String type) || type.isBlank()) {
            throw invalid("rule.type", "必须为 PERCENT_OFF 或 FIXED_AMOUNT_OFF");
        }
        Set<String> allowed = switch (type) {
            case "PERCENT_OFF" -> PERCENT_FIELDS;
            case "FIXED_AMOUNT_OFF" -> FIXED_FIELDS;
            default -> throw invalid("rule.type", "仅支持 PERCENT_OFF 或 FIXED_AMOUNT_OFF");
        };
        for (String key : rawRule.keySet()) {
            if (key == null || !allowed.contains(key)) {
                throw invalid("rule." + key, "不支持的规则字段");
            }
        }
        return switch (type) {
            case "PERCENT_OFF" -> {
                int percentOff = (int) requireInteger(rawRule, "percentOff", "rule.percentOff", 1, 100);
                long minSubtotal = optionalInteger(rawRule, "minSubtotalMinor",
                        "rule.minSubtotalMinor", 0, Long.MAX_VALUE, 0L);
                Long maxDiscount = optionalInteger(rawRule, "maxDiscountMinor",
                        "rule.maxDiscountMinor", 1, Long.MAX_VALUE, null);
                yield new PromotionRule.PercentOff(percentOff, minSubtotal, maxDiscount);
            }
            case "FIXED_AMOUNT_OFF" -> {
                long amountOff = requireInteger(rawRule, "amountOffMinor",
                        "rule.amountOffMinor", 1, Long.MAX_VALUE);
                long minSubtotal = optionalInteger(rawRule, "minSubtotalMinor",
                        "rule.minSubtotalMinor", 0, Long.MAX_VALUE, 0L);
                yield new PromotionRule.FixedAmountOff(amountOff, minSubtotal);
            }
            default -> throw invalid("rule.type", "仅支持 PERCENT_OFF 或 FIXED_AMOUNT_OFF");
        };
    }

    private static long requireInteger(Map<String, Object> rule, String key, String field,
            long min, long max) {
        return wholeNumber(rule.get(key), field, key, true, min, max, null);
    }

    private static Long optionalInteger(Map<String, Object> rule, String key, String field,
            long min, long max, Long fallback) {
        if (!rule.containsKey(key) || rule.get(key) == null) {
            return fallback;
        }
        return wholeNumber(rule.get(key), field, key, false, min, max, fallback);
    }

    private static Long wholeNumber(Object rawValue, String field, String key, boolean required,
            long min, long max, Long fallback) {
        if (rawValue == null) {
            if (required) {
                throw invalid(field, "必须提供整数");
            }
            return fallback;
        }
        if (!(rawValue instanceof Number number)) {
            throw invalid(field, "必须是整数");
        }
        BigDecimal decimal;
        if (number instanceof BigDecimal value) {
            decimal = value;
        } else if (number instanceof BigInteger value) {
            decimal = new BigDecimal(value);
        } else if (number instanceof Byte || number instanceof Short
                || number instanceof Integer || number instanceof Long) {
            decimal = BigDecimal.valueOf(number.longValue());
        } else {
            double value = number.doubleValue();
            if (!Double.isFinite(value)) {
                throw invalid(field, "必须是整数");
            }
            decimal = BigDecimal.valueOf(value);
        }
        long value;
        try {
            value = decimal.longValueExact();
        } catch (ArithmeticException ex) {
            throw invalid(field, "必须是整数");
        }
        if (value < min || value > max) {
            throw invalid(field, "必须在 " + min + " 到 " + max + " 之间");
        }
        return value;
    }

    private static ApiException invalid(String field, String message) {
        return ApiException.validation("促销规则无效", List.of(new FieldViolation(field, message)));
    }
}
