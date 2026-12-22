package com.proactivecommerce.merchant.api;

import com.proactivecommerce.common.security.ActorContext;
import com.proactivecommerce.merchant.api.dto.StorePolicyResponse;
import com.proactivecommerce.merchant.application.MerchantReadService;
import io.swagger.v3.oas.annotations.tags.Tag;
import java.util.List;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RestController;

@RestController
@Tag(name = "店铺政策读取")
public class StorePolicyController {

    private final MerchantReadService merchantReadService;

    public StorePolicyController(MerchantReadService merchantReadService) {
        this.merchantReadService = merchantReadService;
    }

    @GetMapping("/api/v1/store-policies")
    public List<StorePolicyResponse> storePolicies(ActorContext actor) {
        return merchantReadService.listPoliciesForCustomer(actor.requireCustomerId());
    }

    @GetMapping("/internal/v1/store-policies")
    public List<StorePolicyResponse> internalStorePolicies(ActorContext actor) {
        return merchantReadService.listPoliciesForCustomer(actor.requireCustomerId());
    }
}
