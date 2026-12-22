package com.proactivecommerce.promotion.application;

import com.proactivecommerce.common.api.ApiException;
import com.proactivecommerce.common.api.CursorPage;
import com.proactivecommerce.common.api.PageQuery;
import com.proactivecommerce.common.api.TimeIdCursor;
import com.proactivecommerce.promotion.domain.MarketingItem;
import com.proactivecommerce.promotion.domain.MarketingItemKind;
import com.proactivecommerce.promotion.domain.MarketingItemStatus;
import com.proactivecommerce.promotion.domain.PromotionRule;
import com.proactivecommerce.promotion.infrastructure.MarketingItemRepository;
import java.time.Instant;
import java.util.List;
import java.util.Map;
import java.util.Optional;
import java.util.UUID;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.data.domain.PageRequest;

/**
 * Promotion validation and cart-level selection. The best single promotion is
 * chosen by largest discount, then earliest endsAt (null is unbounded), then
 * lexicographically smallest UUID string.
 */
@Service
@Transactional(readOnly = true)
public class PromotionService {

    private static final Logger log = LoggerFactory.getLogger(PromotionService.class);

    private final MarketingItemRepository marketingItemRepository;
    private final PromotionRuleValidator ruleValidator;

    public PromotionService(MarketingItemRepository marketingItemRepository,
            PromotionRuleValidator ruleValidator) {
        this.marketingItemRepository = marketingItemRepository;
        this.ruleValidator = ruleValidator;
    }

    /**
     * Validates and returns the normalized rule map for T-09's PROMOTION_UPSERT.
     */
    public Map<String, Object> validateRule(Map<String, Object> rawRule) {
        return ruleValidator.validate(rawRule).toMap();
    }

    public List<MarketingItem> listByKind(UUID merchantId, MarketingItemKind kind) {
        return marketingItemRepository.findByMerchantIdAndKindOrderByCreatedAtDescIdDesc(merchantId, kind);
    }

    public Optional<MarketingItem> findById(UUID merchantId, UUID id) {
        return marketingItemRepository.findByIdAndMerchantId(id, merchantId);
    }

    public CursorPage<MarketingItem> listPage(UUID merchantId, MarketingItemKind kind,
            Integer limit, String cursor) {
        PageQuery page = PageQuery.of(limit, cursor);
        TimeIdCursor decoded = TimeIdCursor.decode(page.cursor());
        List<MarketingItem> fetched = decoded == null
                ? marketingItemRepository.findFirstPage(
                        merchantId, kind, PageRequest.of(0, page.limit() + 1))
                : marketingItemRepository.findPageAfter(
                        merchantId, kind, decoded.createdAt(), decoded.id(),
                        PageRequest.of(0, page.limit() + 1));
        boolean hasMore = fetched.size() > page.limit();
        List<MarketingItem> items = hasMore ? fetched.subList(0, page.limit()) : fetched;
        String nextCursor = null;
        if (hasMore) {
            MarketingItem last = items.get(items.size() - 1);
            nextCursor = TimeIdCursor.encode(last.getCreatedAt(), last.getId());
        }
        return CursorPage.of(items, nextCursor);
    }

    public long countActive(UUID merchantId, MarketingItemKind kind, Instant now) {
        return marketingItemRepository.findByMerchantIdAndKindAndStatus(
                        merchantId, kind, MarketingItemStatus.ACTIVE)
                .stream()
                .filter(item -> withinWindow(item, now))
                .count();
    }

    public Optional<AppliedPromotion> chooseBestPromotion(UUID merchantId, long subtotalMinor, Instant now) {
        if (subtotalMinor <= 0) {
            return Optional.empty();
        }
        List<MarketingItem> candidates = marketingItemRepository.findByMerchantIdAndKindAndStatus(
                merchantId, MarketingItemKind.PROMOTION, MarketingItemStatus.ACTIVE);
        Candidate best = null;
        for (MarketingItem item : candidates) {
            if (!withinWindow(item, now)) {
                continue;
            }
            PromotionRule rule;
            try {
                rule = ruleValidator.validate(item.getRule());
            } catch (ApiException ex) {
                log.warn("Skipping promotion with invalid rule promotionId={}", item.getId());
                continue;
            }
            long discount = rule.discountFor(subtotalMinor);
            if (discount <= 0) {
                continue;
            }
            Candidate candidate = new Candidate(item, rule.type(), discount);
            if (best == null || wins(candidate, best)) {
                best = candidate;
            }
        }
        if (best == null) {
            return Optional.empty();
        }
        return Optional.of(new AppliedPromotion(
                best.item().getId(),
                best.item().getName(),
                best.ruleType(),
                best.discountMinor()));
    }

    private static boolean withinWindow(MarketingItem item, Instant now) {
        if (item.getStartsAt() != null && now.isBefore(item.getStartsAt())) {
            return false;
        }
        return item.getEndsAt() == null || now.isBefore(item.getEndsAt());
    }

    private static boolean wins(Candidate candidate, Candidate current) {
        if (candidate.discountMinor() != current.discountMinor()) {
            return candidate.discountMinor() > current.discountMinor();
        }
        int endsCompare = compareEnds(candidate.item().getEndsAt(), current.item().getEndsAt());
        if (endsCompare != 0) {
            return endsCompare < 0;
        }
        return candidate.item().getId().toString()
                .compareTo(current.item().getId().toString()) < 0;
    }

    private static int compareEnds(Instant left, Instant right) {
        if (left == null && right == null) {
            return 0;
        }
        if (left == null) {
            return 1;
        }
        if (right == null) {
            return -1;
        }
        return left.compareTo(right);
    }

    private record Candidate(MarketingItem item, String ruleType, long discountMinor) {
    }
}
