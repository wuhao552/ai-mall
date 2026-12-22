package com.proactivecommerce.merchant.api;

import com.proactivecommerce.common.api.CursorPage;
import com.proactivecommerce.common.security.ActorContext;
import com.proactivecommerce.merchant.api.dto.MarketingItemResponse;
import com.proactivecommerce.merchant.api.dto.StorePolicyResponse;
import com.proactivecommerce.merchant.application.MerchantReadService;
import io.swagger.v3.oas.annotations.tags.Tag;
import java.util.List;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;

@RestController
@RequestMapping("/api/v1/merchant")
@Tag(name = "商家读取：促销、活动与政策")
public class MerchantReadController {

    private final MerchantReadService merchantReadService;

    public MerchantReadController(MerchantReadService merchantReadService) {
        this.merchantReadService = merchantReadService;
    }

    @GetMapping("/promotions")
    public CursorPage<MarketingItemResponse> promotions(
            @RequestParam(required = false) Integer limit,
            @RequestParam(required = false) String cursor,
            ActorContext actor) {
        return merchantReadService.listPromotions(actor.requireMerchantId(), limit, cursor);
    }

    @GetMapping("/campaigns")
    public CursorPage<MarketingItemResponse> campaigns(
            @RequestParam(required = false) Integer limit,
            @RequestParam(required = false) String cursor,
            ActorContext actor) {
        return merchantReadService.listCampaigns(actor.requireMerchantId(), limit, cursor);
    }

    @GetMapping("/policies")
    public List<StorePolicyResponse> policies(ActorContext actor) {
        return merchantReadService.listPolicies(actor.requireMerchantId());
    }
}
