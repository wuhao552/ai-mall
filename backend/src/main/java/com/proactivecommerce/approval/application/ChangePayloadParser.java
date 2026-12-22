package com.proactivecommerce.approval.application;

import com.proactivecommerce.approval.domain.ChangeType;
import com.proactivecommerce.catalog.domain.ProductStatus;
import com.proactivecommerce.common.api.ApiException;
import com.proactivecommerce.common.api.FieldViolation;
import com.proactivecommerce.promotion.application.PromotionRuleValidator;
import com.proactivecommerce.promotion.domain.MarketingItemKind;
import com.proactivecommerce.promotion.domain.MarketingItemStatus;
import java.math.BigDecimal;
import java.math.BigInteger;
import java.time.Instant;
import java.time.format.DateTimeParseException;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.regex.Pattern;
import org.springframework.stereotype.Component;

/**
 * Strict allowlist validation for staged-change proposedPayload. The same
 * parser is used when a change is created and again when it is applied.
 */
@Component
public class ChangePayloadParser {

    private static final Pattern CURRENCY = Pattern.compile("^[A-Z]{3}$");
    private static final Set<String> PRODUCT_FIELDS =
            Set.of("title", "description", "category", "attributes", "status");
    private static final Set<String> PRICE_FIELDS = Set.of("priceMinor", "currency");
    private static final Set<String> INVENTORY_FIELDS = Set.of("availableQty", "safetyStock");
    private static final Set<String> MARKETING_FIELDS =
            Set.of("name", "status", "startsAt", "endsAt", "rule", "content");

    private final PromotionRuleValidator promotionRuleValidator;

    public ChangePayloadParser(PromotionRuleValidator promotionRuleValidator) {
        this.promotionRuleValidator = promotionRuleValidator;
    }

    public ChangePayload parse(ChangeType changeType, Map<String, Object> rawPayload) {
        if (rawPayload == null) {
            throw invalid("proposedPayload", "不能为空");
        }
        return switch (changeType) {
            case PRODUCT_UPDATE -> parseProductUpdate(rawPayload);
            case VARIANT_PRICE_UPDATE -> parseVariantPrice(rawPayload);
            case INVENTORY_ADJUST -> parseInventoryAdjust(rawPayload);
            case PROMOTION_UPSERT -> parseMarketing(rawPayload, MarketingItemKind.PROMOTION);
            case CAMPAIGN_UPSERT -> parseMarketing(rawPayload, MarketingItemKind.CAMPAIGN);
        };
    }

    private ChangePayload parseProductUpdate(Map<String, Object> raw) {
        rejectUnknown(raw, PRODUCT_FIELDS);
        String title = null;
        String description = null;
        String category = null;
        Map<String, Object> attributes = null;
        ProductStatus status = null;
        boolean any = false;
        if (raw.containsKey("title")) {
            title = requiredText(raw.get("title"), "proposedPayload.title", true);
            any = true;
        }
        if (raw.containsKey("description")) {
            Object value = raw.get("description");
            if (!(value instanceof String string)) {
                throw invalid("proposedPayload.description", "必须是字符串");
            }
            description = string;
            any = true;
        }
        if (raw.containsKey("category")) {
            category = requiredText(raw.get("category"), "proposedPayload.category", true);
            any = true;
        }
        if (raw.containsKey("attributes")) {
            attributes = requiredMap(raw.get("attributes"), "proposedPayload.attributes");
            any = true;
        }
        if (raw.containsKey("status")) {
            status = parseEnum(ProductStatus.class, raw.get("status"), "proposedPayload.status");
            any = true;
        }
        if (!any) {
            throw invalid("proposedPayload", "至少需要修改一个字段");
        }
        return new ChangePayload.ProductUpdate(title, description, category, attributes, status);
    }

    private ChangePayload parseVariantPrice(Map<String, Object> raw) {
        rejectUnknown(raw, PRICE_FIELDS);
        long priceMinor = requiredWholeNumber(raw.get("priceMinor"),
                "proposedPayload.priceMinor", 0, Long.MAX_VALUE);
        String currency = requiredText(raw.get("currency"), "proposedPayload.currency", true);
        if (!CURRENCY.matcher(currency).matches()) {
            throw invalid("proposedPayload.currency", "必须是三位大写货币代码");
        }
        return new ChangePayload.VariantPrice(priceMinor, currency);
    }

    private ChangePayload parseInventoryAdjust(Map<String, Object> raw) {
        rejectUnknown(raw, INVENTORY_FIELDS);
        Integer availableQty = null;
        Integer safetyStock = null;
        if (raw.containsKey("availableQty")) {
            availableQty = (int) requiredWholeNumber(raw.get("availableQty"),
                    "proposedPayload.availableQty", 0, Integer.MAX_VALUE);
        }
        if (raw.containsKey("safetyStock")) {
            safetyStock = (int) requiredWholeNumber(raw.get("safetyStock"),
                    "proposedPayload.safetyStock", 0, Integer.MAX_VALUE);
        }
        if (availableQty == null && safetyStock == null) {
            throw invalid("proposedPayload", "availableQty 与 safetyStock 至少提供一个");
        }
        return new ChangePayload.InventoryAdjust(availableQty, safetyStock);
    }

    private ChangePayload parseMarketing(Map<String, Object> raw, MarketingItemKind kind) {
        rejectUnknown(raw, MARKETING_FIELDS);
        String name = requiredText(raw.get("name"), "proposedPayload.name", true);
        if (!raw.containsKey("status") || raw.get("status") == null) {
            throw invalid("proposedPayload.status", "不能为空");
        }
        MarketingItemStatus status = parseEnum(
                MarketingItemStatus.class, raw.get("status"), "proposedPayload.status");
        Map<String, Object> content = requiredMap(raw.get("content"), "proposedPayload.content");
        Map<String, Object> rule;
        if (kind == MarketingItemKind.PROMOTION) {
            if (!raw.containsKey("rule") || raw.get("rule") == null) {
                throw invalid("proposedPayload.rule", "促销必须提供规则");
            }
            Map<String, Object> rawRule = requiredMap(raw.get("rule"), "proposedPayload.rule");
            try {
                rule = promotionRuleValidator.validate(rawRule).toMap();
            } catch (ApiException ex) {
                List<FieldViolation> prefixed = ex.getErrors().isEmpty()
                        ? List.of(new FieldViolation("proposedPayload.rule", ex.getDetail()))
                        : ex.getErrors().stream()
                                .map(violation -> new FieldViolation(
                                        "proposedPayload." + violation.field(), violation.message()))
                                .toList();
                throw ApiException.validation("促销规则无效", prefixed);
            }
        } else {
            if (raw.containsKey("rule") && raw.get("rule") != null) {
                Map<String, Object> campaignRule = requiredMap(raw.get("rule"), "proposedPayload.rule");
                if (!campaignRule.isEmpty()) {
                    throw invalid("proposedPayload.rule", "活动不支持规则");
                }
            }
            rule = new LinkedHashMap<>();
        }
        Instant startsAt = optionalInstant(raw.get("startsAt"), "proposedPayload.startsAt");
        Instant endsAt = optionalInstant(raw.get("endsAt"), "proposedPayload.endsAt");
        if (startsAt != null && endsAt != null && !endsAt.isAfter(startsAt)) {
            throw invalid("proposedPayload.endsAt", "endsAt 必须晚于 startsAt");
        }
        return new ChangePayload.MarketingUpsert(kind, name, status, startsAt, endsAt, rule, content);
    }

    private static void rejectUnknown(Map<String, Object> raw, Set<String> allowed) {
        for (String key : raw.keySet()) {
            if (key == null || !allowed.contains(key)) {
                throw invalid("proposedPayload." + key, "不支持的字段");
            }
        }
    }

    private static String requiredText(Object value, String field, boolean trim) {
        if (!(value instanceof String string) || string.isBlank()) {
            throw invalid(field, "必须是非空字符串");
        }
        return trim ? string.trim() : string;
    }

    private static Map<String, Object> requiredMap(Object value, String field) {
        if (!(value instanceof Map<?, ?> map)) {
            throw invalid(field, "必须是 JSON 对象");
        }
        Map<String, Object> result = new LinkedHashMap<>();
        for (Map.Entry<?, ?> entry : map.entrySet()) {
            if (!(entry.getKey() instanceof String key)) {
                throw invalid(field, "对象键必须是字符串");
            }
            result.put(key, entry.getValue());
        }
        return result;
    }

    private static long requiredWholeNumber(Object value, String field, long min, long max) {
        if (value == null) {
            throw invalid(field, "必须提供整数");
        }
        if (!(value instanceof Number number)) {
            throw invalid(field, "必须是整数");
        }
        BigDecimal decimal;
        if (number instanceof BigDecimal decimalValue) {
            decimal = decimalValue;
        } else if (number instanceof BigInteger integer) {
            decimal = new BigDecimal(integer);
        } else if (number instanceof Byte || number instanceof Short
                || number instanceof Integer || number instanceof Long) {
            decimal = BigDecimal.valueOf(number.longValue());
        } else {
            double doubleValue = number.doubleValue();
            if (!Double.isFinite(doubleValue)) {
                throw invalid(field, "必须是整数");
            }
            decimal = BigDecimal.valueOf(doubleValue);
        }
        long result;
        try {
            result = decimal.longValueExact();
        } catch (ArithmeticException ex) {
            throw invalid(field, "必须是整数");
        }
        if (result < min || result > max) {
            throw invalid(field, "必须在 " + min + " 到 " + max + " 之间");
        }
        return result;
    }

    private static <E extends Enum<E>> E parseEnum(Class<E> enumType, Object value, String field) {
        if (!(value instanceof String text) || text.isBlank()) {
            throw invalid(field, "必须是允许的枚举字符串");
        }
        try {
            return Enum.valueOf(enumType, text);
        } catch (IllegalArgumentException ex) {
            throw invalid(field, "不支持的枚举值");
        }
    }

    private static Instant optionalInstant(Object value, String field) {
        if (value == null) {
            return null;
        }
        if (!(value instanceof String text) || text.isBlank()) {
            throw invalid(field, "必须是 ISO 8601 UTC 时间或 null");
        }
        try {
            return Instant.parse(text.trim());
        } catch (DateTimeParseException ex) {
            throw invalid(field, "必须是 ISO 8601 UTC 时间");
        }
    }

    private static ApiException invalid(String field, String message) {
        return ApiException.validation("变更 payload 无效", List.of(new FieldViolation(field, message)));
    }
}
