package com.proactivecommerce.promotion.application;

import com.proactivecommerce.common.api.ApiErrorCode;
import com.proactivecommerce.common.api.ApiException;
import com.proactivecommerce.common.api.FieldViolation;
import com.proactivecommerce.promotion.domain.MarketingItem;
import com.proactivecommerce.promotion.domain.MarketingItemKind;
import com.proactivecommerce.promotion.domain.MarketingItemStatus;
import com.proactivecommerce.promotion.infrastructure.MarketingItemRepository;
import java.time.Instant;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.UUID;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

/**
 * Version-checked promotion/campaign writes for the approval executor. This
 * service is not exposed through HTTP.
 */
@Service
public class MarketingAdminService {

    private final MarketingItemRepository marketingItemRepository;
    private final PromotionRuleValidator ruleValidator;

    public MarketingAdminService(MarketingItemRepository marketingItemRepository,
            PromotionRuleValidator ruleValidator) {
        this.marketingItemRepository = marketingItemRepository;
        this.ruleValidator = ruleValidator;
    }

    @Transactional
    public MarketingItem create(UUID merchantId, MarketingItemKind kind, String name,
            MarketingItemStatus status, Instant startsAt, Instant endsAt,
            Map<String, Object> rule, Map<String, Object> content) {
        validateBasics(name, status, startsAt, endsAt, content);
        Map<String, Object> normalizedRule = normalizeRule(kind, rule);
        MarketingItem item = new MarketingItem(
                UUID.randomUUID(), merchantId, kind, name.trim(), status, startsAt, endsAt,
                normalizedRule, content);
        return marketingItemRepository.save(item);
    }

    @Transactional
    public MarketingItem update(UUID merchantId, UUID itemId, int baseVersion, MarketingItemKind kind,
            String name, MarketingItemStatus status, Instant startsAt, Instant endsAt,
            Map<String, Object> rule, Map<String, Object> content) {
        MarketingItem item = marketingItemRepository.findByIdForUpdate(itemId)
                .orElseThrow(() -> new ApiException(ApiErrorCode.NOT_FOUND, "营销项不存在"));
        if (!item.getMerchantId().equals(merchantId)) {
            throw new ApiException(ApiErrorCode.NOT_FOUND, "营销项不存在");
        }
        if (item.getKind() != kind) {
            throw invalid("changeType 与目标营销项类型不匹配");
        }
        if (item.getVersion() != baseVersion) {
            throw new ApiException(ApiErrorCode.STALE_TARGET_VERSION, "营销项版本已变化，请重新读取后再试");
        }
        validateBasics(name, status, startsAt, endsAt, content);
        Map<String, Object> normalizedRule = normalizeRule(kind, rule);
        item.setName(name.trim());
        item.setStatus(status);
        item.setStartsAt(startsAt);
        item.setEndsAt(endsAt);
        item.setRule(normalizedRule);
        item.setContent(content);
        item.incrementVersion();
        return item;
    }

    private Map<String, Object> normalizeRule(MarketingItemKind kind, Map<String, Object> rule) {
        if (kind == MarketingItemKind.CAMPAIGN) {
            if (rule != null && !rule.isEmpty()) {
                throw invalid("活动不支持规则");
            }
            return new LinkedHashMap<>();
        }
        return ruleValidator.validate(rule).toMap();
    }

    private static void validateBasics(String name, MarketingItemStatus status, Instant startsAt,
            Instant endsAt, Map<String, Object> content) {
        if (name == null || name.isBlank()) {
            throw invalid("name 不能为空");
        }
        if (status == null) {
            throw invalid("status 不能为空");
        }
        if (startsAt != null && endsAt != null && !endsAt.isAfter(startsAt)) {
            throw invalid("endsAt 必须晚于 startsAt");
        }
        if (content == null) {
            throw invalid("content 不能为空");
        }
    }

    private static ApiException invalid(String message) {
        return ApiException.validation(message, List.of(new FieldViolation("payload", message)));
    }
}
