package com.proactivecommerce.approval.application;

import com.proactivecommerce.approval.api.dto.CreateStagedChangeRequest;
import com.proactivecommerce.approval.api.dto.StagedChangeDetailResponse;
import com.proactivecommerce.approval.api.dto.StagedChangeSummaryResponse;
import com.proactivecommerce.approval.domain.ChangeTargetType;
import com.proactivecommerce.approval.domain.ChangeType;
import com.proactivecommerce.approval.domain.RequestedByType;
import com.proactivecommerce.approval.domain.StagedChange;
import com.proactivecommerce.approval.domain.StagedChangeStatus;
import com.proactivecommerce.approval.infrastructure.StagedChangeRepository;
import com.proactivecommerce.catalog.application.CatalogLookupService;
import com.proactivecommerce.catalog.application.ProductAdminSnapshot;
import com.proactivecommerce.catalog.application.ProductAdminService;
import com.proactivecommerce.catalog.application.ProductMetadataUpdate;
import com.proactivecommerce.catalog.application.VariantSnapshot;
import com.proactivecommerce.common.api.ApiErrorCode;
import com.proactivecommerce.common.api.ApiException;
import com.proactivecommerce.common.api.CursorPage;
import com.proactivecommerce.common.api.FieldViolation;
import com.proactivecommerce.common.api.IdempotencyKeys;
import com.proactivecommerce.common.api.PageQuery;
import com.proactivecommerce.common.api.TimeIdCursor;
import com.proactivecommerce.common.outbox.OutboxService;
import com.proactivecommerce.common.persistence.TransactionLocks;
import com.proactivecommerce.inventory.application.InventoryAdjustmentResult;
import com.proactivecommerce.inventory.application.InventoryService;
import com.proactivecommerce.inventory.application.PriceChangeResult;
import com.proactivecommerce.inventory.application.VariantAdminService;
import com.proactivecommerce.merchant.application.MerchantQueryService;
import com.proactivecommerce.promotion.application.MarketingAdminService;
import com.proactivecommerce.promotion.application.PromotionService;
import com.proactivecommerce.promotion.domain.MarketingItem;
import com.proactivecommerce.promotion.domain.MarketingItemKind;
import com.proactivecommerce.promotion.domain.MarketingItemStatus;
import java.time.Duration;
import java.time.Instant;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Optional;
import java.util.UUID;
import org.springframework.data.domain.PageRequest;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

/**
 * Creates staged proposals and applies them only through an explicit human decision.
 *
 * <p>Creation checks the current target version. Approval locks the change and rechecks its
 * status and expiry before delegating to versioned domain updates. Domain changes, decision
 * audit fields and outbox events share the same transaction.
 */
@Service
public class StagedChangeService {

    private static final Duration DEFAULT_TTL = Duration.ofHours(48);
    private static final int MAX_NOTE_LENGTH = 1000;
    private static final String INVENTORY_REASON = "INVENTORY_ADJUST";

    private final StagedChangeRepository stagedChangeRepository;
    private final ChangePayloadParser payloadParser;
    private final StagedChangePreviewBuilder previewBuilder;
    private final TransactionLocks transactionLocks;
    private final CatalogLookupService catalogLookupService;
    private final ProductAdminService productAdminService;
    private final VariantAdminService variantAdminService;
    private final InventoryService inventoryService;
    private final PromotionService promotionService;
    private final MarketingAdminService marketingAdminService;
    private final MerchantQueryService merchantQueryService;
    private final OutboxService outboxService;

    public StagedChangeService(StagedChangeRepository stagedChangeRepository,
            ChangePayloadParser payloadParser,
            StagedChangePreviewBuilder previewBuilder,
            TransactionLocks transactionLocks,
            CatalogLookupService catalogLookupService,
            ProductAdminService productAdminService,
            VariantAdminService variantAdminService,
            InventoryService inventoryService,
            PromotionService promotionService,
            MarketingAdminService marketingAdminService,
            MerchantQueryService merchantQueryService,
            OutboxService outboxService) {
        this.stagedChangeRepository = stagedChangeRepository;
        this.payloadParser = payloadParser;
        this.previewBuilder = previewBuilder;
        this.transactionLocks = transactionLocks;
        this.catalogLookupService = catalogLookupService;
        this.productAdminService = productAdminService;
        this.variantAdminService = variantAdminService;
        this.inventoryService = inventoryService;
        this.promotionService = promotionService;
        this.marketingAdminService = marketingAdminService;
        this.merchantQueryService = merchantQueryService;
        this.outboxService = outboxService;
    }

    @Transactional
    public StagedChangeCreateResult create(UUID merchantId, RequestedByType requestedByType,
            UUID requestedById, String rawIdempotencyKey, CreateStagedChangeRequest request) {
        String idempotencyKey = IdempotencyKeys.require(rawIdempotencyKey);
        transactionLocks.lock("staged-change-create:" + idempotencyKey);
        Optional<StagedChange> existing = stagedChangeRepository.findByIdempotencyKey(idempotencyKey);
        if (existing.isPresent()) {
            StagedChange change = existing.get();
            if (!change.getMerchantId().equals(merchantId)) {
                throw new ApiException(ApiErrorCode.IDEMPOTENCY_CONFLICT,
                        "Idempotency-Key 已被其他商家使用");
            }
            return new StagedChangeCreateResult(toDetail(change), false);
        }
        if (request == null) {
            throw validation("请求体不能为空", "body", "不能为空");
        }
        if (requestedByType == null || requestedById == null) {
            throw validation("请求主体不能为空", "requestedBy", "不能为空");
        }
        String rationale = request.rationale() == null ? null : request.rationale().trim();
        if (rationale == null || rationale.isEmpty()) {
            throw validation("rationale 不能为空", "rationale", "不能为空");
        }
        ChangeType changeType = parseChangeType(request.changeType());
        ChangeTargetType targetType = parseTargetType(request.targetType());
        ChangePayload payload = payloadParser.parse(changeType, request.proposedPayload());
        validateTargetForCreate(merchantId, changeType, targetType, request.targetId(),
                request.baseVersion(), payload);
        Instant now = Instant.now();
        StagedChange change = new StagedChange(
                UUID.randomUUID(),
                merchantId,
                changeType,
                targetType,
                request.targetId(),
                request.proposedPayload(),
                rationale,
                requestedByType,
                requestedById,
                idempotencyKey,
                request.baseVersion(),
                now.plus(DEFAULT_TTL));
        stagedChangeRepository.save(change);
        return new StagedChangeCreateResult(toDetail(change), true);
    }

    @Transactional(readOnly = true)
    public CursorPage<StagedChangeSummaryResponse> list(UUID merchantId, String statusRaw,
            Integer limit, String cursor) {
        PageQuery page = PageQuery.of(limit, cursor);
        StagedChangeStatus status = parseStatus(statusRaw);
        TimeIdCursor decoded = TimeIdCursor.decode(page.cursor());
        int fetchSize = page.limit() + 1;
        List<StagedChange> fetched;
        if (status == null) {
            fetched = decoded == null
                    ? stagedChangeRepository.findFirstPage(merchantId, PageRequest.of(0, fetchSize))
                    : stagedChangeRepository.findPageAfter(merchantId,
                            decoded.createdAt(), decoded.id(), PageRequest.of(0, fetchSize));
        } else {
            fetched = decoded == null
                    ? stagedChangeRepository.findFirstPageByStatus(
                            merchantId, status, PageRequest.of(0, fetchSize))
                    : stagedChangeRepository.findPageAfterByStatus(merchantId, status,
                            decoded.createdAt(), decoded.id(), PageRequest.of(0, fetchSize));
        }
        boolean hasMore = fetched.size() > page.limit();
        List<StagedChange> pageItems = hasMore ? fetched.subList(0, page.limit()) : fetched;
        String nextCursor = null;
        if (hasMore && !pageItems.isEmpty()) {
            StagedChange last = pageItems.get(pageItems.size() - 1);
            nextCursor = TimeIdCursor.encode(last.getCreatedAt(), last.getId());
        }
        List<StagedChangeSummaryResponse> items = pageItems.stream()
                .map(StagedChangeService::toSummary)
                .toList();
        return CursorPage.of(items, nextCursor);
    }

    @Transactional(readOnly = true)
    public StagedChangeDetailResponse get(UUID merchantId, UUID changeId) {
        return toDetail(findChange(merchantId, changeId));
    }

    @Transactional(noRollbackFor = ChangeExpiredException.class)
    public StagedChangeDetailResponse approve(UUID merchantId, UUID changeId,
            String rawIdempotencyKey, String note) {
        return decide(merchantId, changeId, rawIdempotencyKey, note, true);
    }

    @Transactional(noRollbackFor = ChangeExpiredException.class)
    public StagedChangeDetailResponse reject(UUID merchantId, UUID changeId,
            String rawIdempotencyKey, String note) {
        return decide(merchantId, changeId, rawIdempotencyKey, note, false);
    }

    @Transactional(readOnly = true)
    public long countPending(UUID merchantId) {
        return stagedChangeRepository.countByMerchantIdAndStatus(merchantId, StagedChangeStatus.PENDING);
    }

    private StagedChangeDetailResponse decide(UUID merchantId, UUID changeId,
            String rawIdempotencyKey, String note, boolean approve) {
        IdempotencyKeys.require(rawIdempotencyKey);
        String decisionNote = sanitizeNote(note);
        // 行锁将同一变更的并发审批串行化，后续状态判断和应用不会互相穿插。
        StagedChange change = stagedChangeRepository.findByIdForUpdate(changeId)
                .orElseThrow(StagedChangeService::changeNotFound);
        if (!change.getMerchantId().equals(merchantId)) {
            throw changeNotFound();
        }
        // 相同决定已完成时直接返回，重试不会产生第二次业务修改。
        if (approve && change.getStatus() == StagedChangeStatus.APPLIED) {
            return toDetail(change);
        }
        if (!approve && change.getStatus() == StagedChangeStatus.REJECTED) {
            return toDetail(change);
        }
        if (change.getStatus() != StagedChangeStatus.PENDING) {
            throw new ApiException(ApiErrorCode.CONFLICT, "当前状态不允许该审批决定");
        }
        Instant now = Instant.now();
        if (change.getExpiresAt() != null && !now.isBefore(change.getExpiresAt())) {
            change.markExpired(now);
            stagedChangeRepository.save(change);
            throw new ChangeExpiredException();
        }
        // ########################################################################
        // 审批决定分支：根据人工决定应用或拒绝变更
        // 到达条件：变更仍处于 PENDING 且未过期，并已完成当前主体权限检查
        // 批准路径：调用 apply 应用目标变更，再记录 APPLIED 状态和审批审计信息
        // 拒绝路径：只标记 REJECTED，不执行目标业务数据的修改
        // ########################################################################
        // apply 会再次校验目标版本；业务修改、审批审计和事件写入共享当前事务。
        if (approve) {
            apply(change, now);
            change.markApplied(merchantId, now, decisionNote);
        } else {
            change.markRejected(merchantId, now, decisionNote);
        }
        stagedChangeRepository.save(change);
        return toDetail(change);
    }

    private void apply(StagedChange change, Instant now) {
        UUID merchantId = change.getMerchantId();
        ChangePayload payload = payloadParser.parse(change.getChangeType(), change.getProposedPayload());
        switch (change.getChangeType()) {
            case PRODUCT_UPDATE -> {
                // 只有批准后的申请才会进入这里，并调用 ProductAdminService.updateProduct。
                int baseVersion = requireBaseVersion(change);
                ChangePayload.ProductUpdate product = (ChangePayload.ProductUpdate) payload;
                productAdminService.updateProduct(
                        merchantId,
                        change.getTargetId(),
                        baseVersion,
                        new ProductMetadataUpdate(
                                product.title(),
                                product.description(),
                                product.category(),
                                product.attributes(),
                                product.status()));
            }
            case VARIANT_PRICE_UPDATE -> {
                int baseVersion = requireBaseVersion(change);
                ChangePayload.VariantPrice price = (ChangePayload.VariantPrice) payload;
                String merchantCurrency = merchantQueryService.getStore(merchantId).currency();
                if (!merchantCurrency.equals(price.currency())) {
                    throw validation("价格币种必须与商家币种一致",
                            "proposedPayload.currency", "必须与商家币种一致");
                }
                PriceChangeResult result = variantAdminService.updatePrice(
                        merchantId, change.getTargetId(), baseVersion, price.priceMinor(), price.currency());
                if (result.previousPriceMinor() != result.priceMinor()
                        || !result.previousCurrency().equals(result.currency())) {
                    emitPriceChanged(result, merchantId, now);
                }
            }
            case INVENTORY_ADJUST -> {
                int baseVersion = requireBaseVersion(change);
                ChangePayload.InventoryAdjust inventory = (ChangePayload.InventoryAdjust) payload;
                InventoryAdjustmentResult result = inventoryService.adjust(
                        merchantId,
                        change.getTargetId(),
                        baseVersion,
                        inventory.availableQty(),
                        inventory.safetyStock());
                if (result.previousAvailableQty() != result.availableQty()
                        || result.previousSafetyStock() != result.safetyStock()) {
                    emitInventoryChanged(result, merchantId, now);
                }
            }
            case PROMOTION_UPSERT, CAMPAIGN_UPSERT -> {
                ChangePayload.MarketingUpsert marketing = (ChangePayload.MarketingUpsert) payload;
                MarketingItem item;
                if (change.getTargetId() == null) {
                    item = marketingAdminService.create(
                            merchantId,
                            marketing.kind(),
                            marketing.name(),
                            marketing.status(),
                            marketing.startsAt(),
                            marketing.endsAt(),
                            marketing.rule(),
                            marketing.content());
                } else {
                    int baseVersion = requireBaseVersion(change);
                    item = marketingAdminService.update(
                            merchantId,
                            change.getTargetId(),
                            baseVersion,
                            marketing.kind(),
                            marketing.name(),
                            marketing.status(),
                            marketing.startsAt(),
                            marketing.endsAt(),
                            marketing.rule(),
                            marketing.content());
                }
                if (marketing.kind() == MarketingItemKind.PROMOTION
                        && item.getStatus() == MarketingItemStatus.ACTIVE) {
                    emitPromotionActivated(item, now);
                }
            }
        }
    }

    private void validateTargetForCreate(UUID merchantId, ChangeType changeType,
            ChangeTargetType targetType, UUID targetId, Integer baseVersion, ChangePayload payload) {
        ChangeTargetType expected = expectedTargetType(changeType);
        if (targetType != expected) {
            throw validation("targetType 与 changeType 不匹配", "targetType", "与 changeType 不匹配");
        }
        if (changeType == ChangeType.PRODUCT_UPDATE) {
            UUID requiredTarget = requireTargetId(targetId);
            int requiredBase = requireBaseVersionValue(baseVersion);
            ProductAdminSnapshot product = catalogLookupService.getProductForAdmin(merchantId, requiredTarget);
            if (product.version() != requiredBase) {
                throw staleVersion("商品");
            }
            return;
        }
        if (changeType == ChangeType.VARIANT_PRICE_UPDATE
                || changeType == ChangeType.INVENTORY_ADJUST) {
            UUID requiredTarget = requireTargetId(targetId);
            int requiredBase = requireBaseVersionValue(baseVersion);
            VariantSnapshot variant = catalogLookupService.getVariantForAdmin(merchantId, requiredTarget);
            if (variant.variantVersion() != requiredBase) {
                throw staleVersion("商品规格");
            }
            if (changeType == ChangeType.VARIANT_PRICE_UPDATE) {
                ChangePayload.VariantPrice price = (ChangePayload.VariantPrice) payload;
                String merchantCurrency = merchantQueryService.getStore(merchantId).currency();
                if (!merchantCurrency.equals(price.currency())) {
                    throw validation("价格币种必须与商家币种一致",
                            "proposedPayload.currency", "必须与商家币种一致");
                }
            }
            return;
        }
        if (targetId == null) {
            if (baseVersion != null) {
                throw validation("新建促销/活动不能提供 baseVersion",
                        "baseVersion", "新建时不能提供");
            }
            return;
        }
        int requiredBase = requireBaseVersionValue(baseVersion);
        MarketingItem target = promotionService.findById(merchantId, targetId)
                .orElseThrow(() -> new ApiException(ApiErrorCode.NOT_FOUND, "营销项不存在"));
        MarketingItemKind expectedKind = changeType == ChangeType.PROMOTION_UPSERT
                ? MarketingItemKind.PROMOTION
                : MarketingItemKind.CAMPAIGN;
        if (target.getKind() != expectedKind) {
            throw validation("targetId 对应营销项类型与 changeType 不匹配",
                    "targetId", "营销项类型不匹配");
        }
        if (target.getVersion() != requiredBase) {
            throw staleVersion("营销项");
        }
    }

    private static ChangeTargetType expectedTargetType(ChangeType changeType) {
        return switch (changeType) {
            case PRODUCT_UPDATE -> ChangeTargetType.PRODUCT;
            case VARIANT_PRICE_UPDATE, INVENTORY_ADJUST -> ChangeTargetType.PRODUCT_VARIANT;
            case PROMOTION_UPSERT, CAMPAIGN_UPSERT -> ChangeTargetType.MARKETING_ITEM;
        };
    }

    private static UUID requireTargetId(UUID targetId) {
        if (targetId == null) {
            throw validation("targetId 不能为空", "targetId", "不能为空");
        }
        return targetId;
    }

    private static int requireBaseVersionValue(Integer baseVersion) {
        if (baseVersion == null || baseVersion <= 0) {
            throw validation("已有目标必须提供正的 baseVersion", "baseVersion", "必须为正整数");
        }
        return baseVersion;
    }

    private static int requireBaseVersion(StagedChange change) {
        if (change.getBaseVersion() == null || change.getBaseVersion() <= 0) {
            throw validation("变更缺少 baseVersion", "baseVersion", "不能为空");
        }
        return change.getBaseVersion();
    }

    private static ChangeType parseChangeType(String raw) {
        if (raw == null || raw.isBlank()) {
            throw validation("changeType 不能为空", "changeType", "不能为空");
        }
        try {
            return ChangeType.valueOf(raw.trim());
        } catch (IllegalArgumentException ex) {
            throw validation("不支持的 changeType", "changeType", "不在允许列表内");
        }
    }

    private static ChangeTargetType parseTargetType(String raw) {
        if (raw == null || raw.isBlank()) {
            throw validation("targetType 不能为空", "targetType", "不能为空");
        }
        try {
            return ChangeTargetType.valueOf(raw.trim());
        } catch (IllegalArgumentException ex) {
            throw validation("不支持的 targetType", "targetType", "不在允许列表内");
        }
    }

    private static StagedChangeStatus parseStatus(String raw) {
        if (raw == null || raw.isBlank()) {
            return null;
        }
        try {
            return StagedChangeStatus.valueOf(raw.trim());
        } catch (IllegalArgumentException ex) {
            throw validation("不支持的变更状态", "status", "不在允许列表内");
        }
    }

    private StagedChange findChange(UUID merchantId, UUID changeId) {
        return stagedChangeRepository.findByIdAndMerchantId(changeId, merchantId)
                .orElseThrow(StagedChangeService::changeNotFound);
    }

    private StagedChangeDetailResponse toDetail(StagedChange change) {
        StagedChangePreview preview = change.getStatus() == StagedChangeStatus.PENDING
                ? previewBuilder.build(change)
                : new StagedChangePreview(null, List.of());
        return new StagedChangeDetailResponse(
                change.getId(),
                change.getMerchantId(),
                change.getChangeType().name(),
                change.getTargetType().name(),
                change.getTargetId(),
                new LinkedHashMap<>(change.getProposedPayload()),
                change.getRationale(),
                change.getStatus().name(),
                change.getRequestedByType().name(),
                change.getRequestedById(),
                change.getIdempotencyKey(),
                change.getBaseVersion(),
                change.getDecidedBy(),
                change.getDecidedAt(),
                change.getAppliedAt(),
                change.getDecisionNote(),
                change.getExpiresAt(),
                change.getCreatedAt(),
                change.getUpdatedAt(),
                preview.currentTarget(),
                preview.diff());
    }

    private static StagedChangeSummaryResponse toSummary(StagedChange change) {
        return new StagedChangeSummaryResponse(
                change.getId(),
                change.getMerchantId(),
                change.getChangeType().name(),
                change.getTargetType().name(),
                change.getTargetId(),
                change.getRationale(),
                change.getStatus().name(),
                change.getRequestedByType().name(),
                change.getRequestedById(),
                change.getIdempotencyKey(),
                change.getBaseVersion(),
                change.getDecidedBy(),
                change.getDecidedAt(),
                change.getAppliedAt(),
                change.getDecisionNote(),
                change.getExpiresAt(),
                change.getCreatedAt(),
                change.getUpdatedAt());
    }

    private void emitPriceChanged(PriceChangeResult result, UUID merchantId, Instant now) {
        Map<String, Object> data = new LinkedHashMap<>();
        data.put("variantId", result.variantId());
        data.put("merchantId", merchantId);
        data.put("oldPriceMinor", result.previousPriceMinor());
        data.put("newPriceMinor", result.priceMinor());
        data.put("currency", result.currency());
        data.put("occurredAt", now);
        outboxService.append("price.changed", merchantId, null, data);
    }

    private void emitInventoryChanged(InventoryAdjustmentResult result, UUID merchantId, Instant now) {
        Map<String, Object> data = new LinkedHashMap<>();
        data.put("variantId", result.variantId());
        data.put("merchantId", merchantId);
        data.put("availableQty", result.availableQty());
        data.put("previousQty", result.previousAvailableQty());
        data.put("safetyStock", result.safetyStock());
        data.put("reason", INVENTORY_REASON);
        data.put("occurredAt", now);
        outboxService.append("inventory.level.changed", merchantId, null, data);
    }

    private void emitPromotionActivated(MarketingItem item, Instant now) {
        Map<String, Object> data = new LinkedHashMap<>();
        data.put("promotionId", item.getId());
        data.put("merchantId", item.getMerchantId());
        data.put("name", item.getName());
        data.put("startsAt", item.getStartsAt());
        data.put("endsAt", item.getEndsAt());
        data.put("occurredAt", now);
        outboxService.append("promotion.activated", item.getMerchantId(), null, data);
    }

    private static String sanitizeNote(String note) {
        if (note == null) {
            return null;
        }
        String trimmed = note.trim();
        if (trimmed.isEmpty()) {
            return null;
        }
        if (trimmed.length() > MAX_NOTE_LENGTH) {
            throw validation("note 不能超过 " + MAX_NOTE_LENGTH + " 个字符",
                    "note", "长度不能超过 " + MAX_NOTE_LENGTH);
        }
        return trimmed;
    }

    private static ApiException validation(String detail, String field, String message) {
        return ApiException.validation(detail, List.of(new FieldViolation(field, message)));
    }

    private static ApiException staleVersion(String targetLabel) {
        return new ApiException(ApiErrorCode.STALE_TARGET_VERSION,
                targetLabel + "版本已变化，请重新读取后再试");
    }

    private static ApiException changeNotFound() {
        return new ApiException(ApiErrorCode.NOT_FOUND, "变更不存在");
    }
}
