package com.proactivecommerce.merchant.api;

import com.proactivecommerce.common.api.TimeRange;
import com.proactivecommerce.common.security.ActorContext;
import com.proactivecommerce.merchant.api.dto.MerchantAnalyticsOverviewResponse;
import com.proactivecommerce.merchant.api.dto.ProductPerformanceResponse;
import com.proactivecommerce.merchant.application.MerchantAnalyticsService;
import io.swagger.v3.oas.annotations.tags.Tag;
import java.util.UUID;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;

@RestController
@RequestMapping("/internal/v1/merchants/{merchantId}/analytics")
@Tag(name = "内部商家经营分析")
public class InternalMerchantAnalyticsController {

    private final MerchantAnalyticsService analyticsService;

    public InternalMerchantAnalyticsController(MerchantAnalyticsService analyticsService) {
        this.analyticsService = analyticsService;
    }

    @GetMapping("/overview")
    public MerchantAnalyticsOverviewResponse overview(@PathVariable UUID merchantId,
            @RequestParam String from, @RequestParam String to, ActorContext actor) {
        actor.requireMerchant(merchantId);
        return analyticsService.overview(merchantId, TimeRange.parse(from, to));
    }

    @GetMapping("/products")
    public ProductPerformanceResponse products(@PathVariable UUID merchantId,
            @RequestParam String from, @RequestParam String to, ActorContext actor) {
        actor.requireMerchant(merchantId);
        return analyticsService.productPerformance(merchantId, TimeRange.parse(from, to));
    }
}
