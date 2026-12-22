package com.proactivecommerce.merchant.api;

import com.proactivecommerce.common.api.TimeRange;
import com.proactivecommerce.common.security.ActorContext;
import com.proactivecommerce.merchant.api.dto.MerchantAnalyticsOverviewResponse;
import com.proactivecommerce.merchant.api.dto.ProductPerformanceResponse;
import com.proactivecommerce.merchant.application.MerchantAnalyticsService;
import io.swagger.v3.oas.annotations.tags.Tag;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;

@RestController
@RequestMapping("/api/v1/merchant/analytics")
@Tag(name = "商家经营分析")
public class MerchantAnalyticsController {

    private final MerchantAnalyticsService analyticsService;

    public MerchantAnalyticsController(MerchantAnalyticsService analyticsService) {
        this.analyticsService = analyticsService;
    }

    @GetMapping("/overview")
    public MerchantAnalyticsOverviewResponse overview(@RequestParam String from, @RequestParam String to,
            ActorContext actor) {
        TimeRange range = TimeRange.parse(from, to);
        return analyticsService.overview(actor.requireMerchantId(), range);
    }

    @GetMapping("/products")
    public ProductPerformanceResponse products(@RequestParam String from, @RequestParam String to,
            ActorContext actor) {
        TimeRange range = TimeRange.parse(from, to);
        return analyticsService.productPerformance(actor.requireMerchantId(), range);
    }
}
