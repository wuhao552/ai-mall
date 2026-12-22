package com.proactivecommerce.merchant.api;

import com.proactivecommerce.common.api.CursorPage;
import com.proactivecommerce.common.security.ActorContext;
import com.proactivecommerce.merchant.api.dto.MarketingItemResponse;
import com.proactivecommerce.merchant.api.dto.MerchantContextResponse;
import com.proactivecommerce.merchant.api.dto.StorePolicyResponse;
import com.proactivecommerce.merchant.application.MerchantReadService;
import io.swagger.v3.oas.annotations.tags.Tag;
import java.util.List;
import java.util.UUID;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;

@RestController
@RequestMapping("/internal/v1/merchants/{merchantId}")
@Tag(name = "内部商家读取工具")
public class InternalMerchantReadController {

    private final MerchantReadService merchantReadService;

    public InternalMerchantReadController(MerchantReadService merchantReadService) {
        this.merchantReadService = merchantReadService;
    }

    @GetMapping("/promotions")
    public CursorPage<MarketingItemResponse> promotions(@PathVariable UUID merchantId,
            @RequestParam(required = false) Integer limit,
            @RequestParam(required = false) String cursor,
            ActorContext actor) {
        actor.requireMerchant(merchantId);
        return merchantReadService.listPromotions(merchantId, limit, cursor);
    }

    @GetMapping("/campaigns")
    public CursorPage<MarketingItemResponse> campaigns(@PathVariable UUID merchantId,
            @RequestParam(required = false) Integer limit,
            @RequestParam(required = false) String cursor,
            ActorContext actor) {
        actor.requireMerchant(merchantId);
        return merchantReadService.listCampaigns(merchantId, limit, cursor);
    }

    @GetMapping("/policies")
    public List<StorePolicyResponse> policies(@PathVariable UUID merchantId, ActorContext actor) {
        actor.requireMerchant(merchantId);
        return merchantReadService.listPolicies(merchantId);
    }

    @GetMapping("/context")
    public MerchantContextResponse context(@PathVariable UUID merchantId, ActorContext actor) {
        actor.requireMerchant(merchantId);
        return merchantReadService.getMerchantContext(merchantId);
    }
}
