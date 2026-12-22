package com.proactivecommerce.behavior.application;

import com.proactivecommerce.behavior.api.dto.BehaviorEventRequest;
import com.proactivecommerce.behavior.api.dto.BehaviorEventResponse;
import com.proactivecommerce.catalog.application.CatalogLookupService;
import com.proactivecommerce.catalog.application.VariantSnapshot;
import com.proactivecommerce.common.api.ApiErrorCode;
import com.proactivecommerce.common.api.ApiException;
import com.proactivecommerce.common.api.FieldViolation;
import com.proactivecommerce.common.outbox.OutboxService;
import com.proactivecommerce.customer.domain.Customer;
import com.proactivecommerce.customer.infrastructure.CustomerRepository;
import java.time.Instant;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.UUID;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

/**
 * Validates whitelisted behavior events and writes them as behavior-event
 * outbox rows. The customer and merchant are derived from the bound actor and
 * referenced catalog rows, never from request-supplied subject ids.
 */
@Service
public class BehaviorEventService {

    private static final Set<String> EVENT_TYPES = Set.of(
            "product_viewed",
            "search_performed",
            "category_viewed",
            "cart_item_added",
            "cart_item_removed",
            "checkout_handoff_requested",
            "assistant_opened");

    private static final Map<String, Set<String>> ALLOWED_PROPERTIES = Map.of(
            "product_viewed", Set.of(),
            "search_performed", Set.of("query"),
            "category_viewed", Set.of("category"),
            "cart_item_added", Set.of("quantity"),
            "cart_item_removed", Set.of("quantity"),
            "checkout_handoff_requested", Set.of(),
            "assistant_opened", Set.of());

    private static final int MAX_QUERY_LENGTH = 200;
    private static final int MAX_CATEGORY_LENGTH = 100;
    private static final long MAX_QUANTITY = 100000;

    private final CustomerRepository customerRepository;
    private final CatalogLookupService catalogLookupService;
    private final OutboxService outboxService;

    public BehaviorEventService(CustomerRepository customerRepository,
            CatalogLookupService catalogLookupService,
            OutboxService outboxService) {
        this.customerRepository = customerRepository;
        this.catalogLookupService = catalogLookupService;
        this.outboxService = outboxService;
    }

    @Transactional
    public BehaviorEventResponse record(UUID customerId, BehaviorEventRequest request) {
        Customer customer = customerRepository.findById(customerId)
                .orElseThrow(() -> new ApiException(ApiErrorCode.NOT_FOUND, "客户不存在"));
        UUID merchantId = customer.getMerchant().getId();
        String eventType = validateEventType(request.eventType());
        Map<String, Object> properties = validateProperties(eventType, request.properties());
        References references = validateAndResolveReferences(eventType, request, merchantId);

        Instant occurredAt = Instant.now();
        Map<String, Object> payload = new LinkedHashMap<>();
        payload.put("sessionId", request.sessionId().trim());
        payload.put("eventType", eventType);
        if (references.productId() != null) {
            payload.put("productId", references.productId());
        }
        if (references.variantId() != null) {
            payload.put("variantId", references.variantId());
        }
        if (!properties.isEmpty()) {
            payload.put("properties", properties);
        }
        payload.put("occurredAt", occurredAt);

        outboxService.appendIfAbsent(
                request.eventId(),
                "behavior.event.recorded",
                1,
                occurredAt,
                merchantId,
                customerId,
                payload,
                null);
        return new BehaviorEventResponse(true, request.eventId());
    }

    private References validateAndResolveReferences(String eventType, BehaviorEventRequest request,
            UUID merchantId) {
        UUID productId = request.productId();
        UUID variantId = request.variantId();
        switch (eventType) {
            case "product_viewed" -> {
                if (productId == null && variantId == null) {
                    throw invalid("productId", "productId 或 variantId 至少提供一个");
                }
            }
            case "search_performed", "category_viewed", "checkout_handoff_requested", "assistant_opened" -> {
                if (productId != null) {
                    throw invalid("productId", eventType + " 不接受 productId");
                }
                if (variantId != null) {
                    throw invalid("variantId", eventType + " 不接受 variantId");
                }
            }
            case "cart_item_added", "cart_item_removed" -> {
                if (variantId == null) {
                    throw invalid("variantId", eventType + " 必须提供 variantId");
                }
            }
            default -> throw invalid("eventType", "不支持的事件类型");
        }

        if (variantId != null) {
            VariantSnapshot variant;
            try {
                variant = catalogLookupService.getVariant(variantId);
            } catch (ApiException ex) {
                if (ex.getCode() == ApiErrorCode.NOT_FOUND) {
                    throw invalid("variantId", "规格不存在");
                }
                throw ex;
            }
            if (!variant.merchantId().equals(merchantId)) {
                throw invalid("variantId", "规格不存在");
            }
            if (productId != null && !productId.equals(variant.productId())) {
                throw invalid("productId", "productId 与 variantId 不匹配");
            }
            return new References(variant.productId(), variant.variantId());
        }
        if (productId != null) {
            UUID productMerchantId;
            try {
                productMerchantId = catalogLookupService.getProductMerchantId(productId);
            } catch (ApiException ex) {
                if (ex.getCode() == ApiErrorCode.NOT_FOUND) {
                    throw invalid("productId", "商品不存在");
                }
                throw ex;
            }
            if (!productMerchantId.equals(merchantId)) {
                throw invalid("productId", "商品不存在");
            }
            return new References(productId, null);
        }
        return new References(null, null);
    }

    private static String validateEventType(String rawEventType) {
        String eventType = rawEventType == null ? "" : rawEventType.trim();
        if (!EVENT_TYPES.contains(eventType)) {
            throw invalid("eventType", "事件类型不在白名单内");
        }
        return eventType;
    }

    private static Map<String, Object> validateProperties(String eventType, Map<String, Object> properties) {
        Set<String> allowed = ALLOWED_PROPERTIES.get(eventType);
        Map<String, Object> normalized = new LinkedHashMap<>();
        if (properties != null) {
            for (Map.Entry<String, Object> entry : properties.entrySet()) {
                String key = entry.getKey();
                if (key == null || !allowed.contains(key)) {
                    throw invalid("properties." + key, "不允许的事件属性");
                }
                switch (key) {
                    case "query" -> normalized.put("query",
                            requireText(entry.getValue(), "properties.query", MAX_QUERY_LENGTH));
                    case "category" -> normalized.put("category",
                            requireText(entry.getValue(), "properties.category", MAX_CATEGORY_LENGTH));
                    case "quantity" -> normalized.put("quantity",
                            requireQuantity(entry.getValue()));
                    default -> throw invalid("properties." + key, "不允许的事件属性");
                }
            }
        }
        if ("search_performed".equals(eventType) && !normalized.containsKey("query")) {
            throw invalid("properties.query", "search_performed 必须提供 query");
        }
        if ("category_viewed".equals(eventType) && !normalized.containsKey("category")) {
            throw invalid("properties.category", "category_viewed 必须提供 category");
        }
        return normalized;
    }

    private static String requireText(Object value, String field, int maxLength) {
        if (!(value instanceof String text) || text.isBlank()) {
            throw invalid(field, "必须是非空字符串");
        }
        String trimmed = text.trim();
        if (trimmed.length() > maxLength) {
            throw invalid(field, "长度不能超过 " + maxLength);
        }
        return trimmed;
    }

    private static long requireQuantity(Object value) {
        if (!(value instanceof Number number)) {
            throw invalid("properties.quantity", "必须是正整数");
        }
        double numeric = number.doubleValue();
        if (!Double.isFinite(numeric)
                || numeric != Math.rint(numeric)
                || numeric <= 0
                || numeric > MAX_QUANTITY) {
            throw invalid("properties.quantity", "必须是 1 到 " + MAX_QUANTITY + " 之间的整数");
        }
        return number.longValue();
    }

    private static ApiException invalid(String field, String message) {
        return ApiException.validation("事件参数校验失败", List.of(new FieldViolation(field, message)));
    }

    private record References(UUID productId, UUID variantId) {
    }
}
