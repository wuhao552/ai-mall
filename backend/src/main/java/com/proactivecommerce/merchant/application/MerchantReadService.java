package com.proactivecommerce.merchant.application;

import com.proactivecommerce.common.api.CursorPage;
import com.proactivecommerce.customer.application.CustomerService;
import com.proactivecommerce.merchant.api.dto.MarketingItemResponse;
import com.proactivecommerce.merchant.api.dto.MerchantContextResponse;
import com.proactivecommerce.merchant.api.dto.StorePolicyResponse;
import com.proactivecommerce.promotion.application.PromotionService;
import com.proactivecommerce.promotion.domain.MarketingItem;
import com.proactivecommerce.promotion.domain.MarketingItemKind;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.UUID;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

@Service
@Transactional(readOnly = true)
public class MerchantReadService {

    private final MerchantQueryService merchantQueryService;
    private final PromotionService promotionService;
    private final CustomerService customerService;

    public MerchantReadService(MerchantQueryService merchantQueryService,
            PromotionService promotionService,
            CustomerService customerService) {
        this.merchantQueryService = merchantQueryService;
        this.promotionService = promotionService;
        this.customerService = customerService;
    }

    public CursorPage<MarketingItemResponse> listPromotions(UUID merchantId, Integer limit, String cursor) {
        return listMarketingItems(merchantId, MarketingItemKind.PROMOTION, limit, cursor);
    }

    public CursorPage<MarketingItemResponse> listCampaigns(UUID merchantId, Integer limit, String cursor) {
        return listMarketingItems(merchantId, MarketingItemKind.CAMPAIGN, limit, cursor);
    }

    public List<StorePolicyResponse> listPolicies(UUID merchantId) {
        return merchantQueryService.getPolicies(merchantId).stream()
                .map(MerchantReadService::toPolicy)
                .toList();
    }

    public List<StorePolicyResponse> listPoliciesForCustomer(UUID customerId) {
        return listPolicies(customerService.getMerchantId(customerId));
    }

    public MerchantContextResponse getMerchantContext(UUID merchantId) {
        MerchantContextInfo info = merchantQueryService.getMerchantContext(merchantId);
        return new MerchantContextResponse(
                info.merchantId(),
                info.name(),
                info.timezone(),
                info.currency(),
                info.policies().stream().map(MerchantReadService::toPolicy).toList());
    }

    private CursorPage<MarketingItemResponse> listMarketingItems(UUID merchantId, MarketingItemKind kind,
            Integer limit, String cursor) {
        CursorPage<MarketingItem> page = promotionService.listPage(merchantId, kind, limit, cursor);
        List<MarketingItemResponse> items = page.items().stream()
                .map(MerchantReadService::toMarketingItem)
                .toList();
        return CursorPage.of(items, page.nextCursor());
    }

    private static MarketingItemResponse toMarketingItem(MarketingItem item) {
        return new MarketingItemResponse(
                item.getId(),
                item.getMerchantId(),
                item.getKind().name(),
                item.getName(),
                item.getStatus().name(),
                item.getStartsAt(),
                item.getEndsAt(),
                copyMap(item.getRule()),
                copyMap(item.getContent()),
                item.getVersion(),
                item.getCreatedAt(),
                item.getUpdatedAt());
    }

    private static StorePolicyResponse toPolicy(Map<String, Object> policy) {
        if (policy == null) {
            return new StorePolicyResponse(null, null, null);
        }
        return new StorePolicyResponse(
                stringValue(policy.get("type")),
                stringValue(policy.get("title")),
                stringValue(policy.get("body")));
    }

    private static Map<String, Object> copyMap(Map<String, Object> map) {
        return map == null ? new LinkedHashMap<>() : new LinkedHashMap<>(map);
    }

    private static String stringValue(Object value) {
        return value == null ? null : value.toString();
    }
}
