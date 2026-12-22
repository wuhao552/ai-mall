package com.proactivecommerce.merchant.application;

import com.proactivecommerce.approval.application.StagedChangeService;
import com.proactivecommerce.common.api.TimeRange;
import com.proactivecommerce.inventory.application.InventoryQueryService;
import com.proactivecommerce.merchant.api.dto.MerchantAnalyticsOverviewResponse;
import com.proactivecommerce.merchant.api.dto.MerchantMetricsResponse;
import com.proactivecommerce.merchant.api.dto.MetricDefinitionResponse;
import com.proactivecommerce.merchant.api.dto.ProductPerformanceItemResponse;
import com.proactivecommerce.merchant.api.dto.ProductPerformanceResponse;
import com.proactivecommerce.order.application.OrderAnalyticsService;
import com.proactivecommerce.order.application.OrderSalesSummary;
import com.proactivecommerce.order.application.ProductSalesSummary;
import com.proactivecommerce.promotion.application.PromotionService;
import com.proactivecommerce.promotion.domain.MarketingItemKind;
import java.time.Instant;
import java.util.List;
import java.util.UUID;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

@Service
@Transactional(readOnly = true)
public class MerchantAnalyticsService {

    private final MerchantQueryService merchantQueryService;
    private final OrderAnalyticsService orderAnalyticsService;
    private final InventoryQueryService inventoryQueryService;
    private final PromotionService promotionService;
    private final StagedChangeService stagedChangeService;

    public MerchantAnalyticsService(MerchantQueryService merchantQueryService,
            OrderAnalyticsService orderAnalyticsService,
            InventoryQueryService inventoryQueryService,
            PromotionService promotionService,
            StagedChangeService stagedChangeService) {
        this.merchantQueryService = merchantQueryService;
        this.orderAnalyticsService = orderAnalyticsService;
        this.inventoryQueryService = inventoryQueryService;
        this.promotionService = promotionService;
        this.stagedChangeService = stagedChangeService;
    }

    public MerchantAnalyticsOverviewResponse overview(UUID merchantId, TimeRange range) {
        StoreInfo store = merchantQueryService.getStore(merchantId);
        OrderSalesSummary sales = orderAnalyticsService.summarize(merchantId, range.from(), range.to());
        Instant now = Instant.now();
        MerchantMetricsResponse metrics = new MerchantMetricsResponse(
                sales.gmvMinor(),
                sales.orderCount(),
                sales.unitsSold(),
                inventoryQueryService.countLowStock(merchantId),
                stagedChangeService.countPending(merchantId),
                promotionService.countActive(merchantId, MarketingItemKind.PROMOTION, now),
                promotionService.countActive(merchantId, MarketingItemKind.CAMPAIGN, now));
        return new MerchantAnalyticsOverviewResponse(
                merchantId,
                range.from(),
                range.to(),
                store.timezone(),
                store.currency(),
                metrics,
                overviewDefinitions());
    }

    public ProductPerformanceResponse productPerformance(UUID merchantId, TimeRange range) {
        StoreInfo store = merchantQueryService.getStore(merchantId);
        List<ProductPerformanceItemResponse> items = orderAnalyticsService
                .productPerformance(merchantId, range.from(), range.to())
                .stream()
                .map(MerchantAnalyticsService::toItem)
                .toList();
        return new ProductPerformanceResponse(
                merchantId,
                range.from(),
                range.to(),
                store.timezone(),
                store.currency(),
                items,
                productDefinitions());
    }

    private static ProductPerformanceItemResponse toItem(ProductSalesSummary summary) {
        return new ProductPerformanceItemResponse(
                summary.productId(),
                summary.productTitle(),
                summary.unitsSold(),
                summary.salesMinor(),
                summary.currency());
    }

    private static List<MetricDefinitionResponse> overviewDefinitions() {
        return List.of(
                new MetricDefinitionResponse("gmvMinor", "GMV（成交总额）", "minor",
                        "范围 [from, to) 内 status=CONFIRMED 订单的 total_minor 合计；按 orders.created_at UTC 归属。"),
                new MetricDefinitionResponse("orderCount", "订单数", "count",
                        "范围 [from, to) 内 status=CONFIRMED 的订单数量。"),
                new MetricDefinitionResponse("unitsSold", "销量", "count",
                        "范围 [from, to) 内 CONFIRMED 订单快照中各明细 quantity 合计。"),
                new MetricDefinitionResponse("lowStockVariantCount", "低库存规格数", "count",
                        "当前 available_qty <= safety_stock 的规格数量（实时快照，不受时间范围影响）。"),
                new MetricDefinitionResponse("pendingChangeCount", "待审批变更数", "count",
                        "当前 status=PENDING 的商家变更数量（实时快照）。"),
                new MetricDefinitionResponse("activePromotionCount", "活跃促销数", "count",
                        "当前 status=ACTIVE 且处于有效期内的促销数量（实时快照）。"),
                new MetricDefinitionResponse("activeCampaignCount", "活跃活动数", "count",
                        "当前 status=ACTIVE 且处于有效期内的活动数量（实时快照）。"));
    }

    private static List<MetricDefinitionResponse> productDefinitions() {
        return List.of(
                new MetricDefinitionResponse("unitsSold", "销量", "count",
                        "范围 [from, to) 内 CONFIRMED 订单明细中该商品的 quantity 合计。"),
                new MetricDefinitionResponse("salesMinor", "销售额", "minor",
                        "范围 [from, to) 内 CONFIRMED 订单明细中该商品的 line_total_minor 合计；商品标题取订单快照。"));
    }
}
