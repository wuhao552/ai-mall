package com.proactivecommerce.promotion.domain;

import java.util.LinkedHashMap;
import java.util.Map;

/**
 * Validated promotion rule. The first version supports a single cart-level
 * percentage or fixed-amount discount; the full selection and rounding rules
 * are documented in docs/domain-model.md.
 */
public sealed interface PromotionRule permits PromotionRule.PercentOff, PromotionRule.FixedAmountOff {

    String type();

    long minSubtotalMinor();

    long discountFor(long subtotalMinor);

    Map<String, Object> toMap();

    record PercentOff(int percentOff, long minSubtotalMinor, Long maxDiscountMinor) implements PromotionRule {

        public PercentOff {
            if (percentOff < 1 || percentOff > 100) {
                throw new IllegalArgumentException("percentOff must be between 1 and 100");
            }
            if (minSubtotalMinor < 0) {
                throw new IllegalArgumentException("minSubtotalMinor must not be negative");
            }
            if (maxDiscountMinor != null && maxDiscountMinor <= 0) {
                throw new IllegalArgumentException("maxDiscountMinor must be positive when present");
            }
        }

        @Override
        public String type() {
            return "PERCENT_OFF";
        }

        @Override
        public long discountFor(long subtotalMinor) {
            if (subtotalMinor < minSubtotalMinor) {
                return 0;
            }
            long discount = (subtotalMinor / 100) * percentOff
                    + ((subtotalMinor % 100) * percentOff) / 100;
            if (maxDiscountMinor != null) {
                discount = Math.min(discount, maxDiscountMinor);
            }
            return Math.max(0, Math.min(discount, subtotalMinor));
        }

        @Override
        public Map<String, Object> toMap() {
            Map<String, Object> map = new LinkedHashMap<>();
            map.put("type", type());
            map.put("percentOff", percentOff);
            if (minSubtotalMinor > 0) {
                map.put("minSubtotalMinor", minSubtotalMinor);
            }
            if (maxDiscountMinor != null) {
                map.put("maxDiscountMinor", maxDiscountMinor);
            }
            return map;
        }
    }

    record FixedAmountOff(long amountOffMinor, long minSubtotalMinor) implements PromotionRule {

        public FixedAmountOff {
            if (amountOffMinor <= 0) {
                throw new IllegalArgumentException("amountOffMinor must be positive");
            }
            if (minSubtotalMinor < 0) {
                throw new IllegalArgumentException("minSubtotalMinor must not be negative");
            }
        }

        @Override
        public String type() {
            return "FIXED_AMOUNT_OFF";
        }

        @Override
        public long discountFor(long subtotalMinor) {
            if (subtotalMinor < minSubtotalMinor) {
                return 0;
            }
            return Math.max(0, Math.min(amountOffMinor, subtotalMinor));
        }

        @Override
        public Map<String, Object> toMap() {
            Map<String, Object> map = new LinkedHashMap<>();
            map.put("type", type());
            map.put("amountOffMinor", amountOffMinor);
            if (minSubtotalMinor > 0) {
                map.put("minSubtotalMinor", minSubtotalMinor);
            }
            return map;
        }
    }
}
