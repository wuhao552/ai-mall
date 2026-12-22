package com.proactivecommerce.customer.api;

import com.proactivecommerce.common.security.ActorContext;
import com.proactivecommerce.customer.api.dto.ConsentResponse;
import com.proactivecommerce.customer.api.dto.ConsentUpdateRequest;
import com.proactivecommerce.customer.api.dto.MeResponse;
import com.proactivecommerce.customer.application.CustomerService;
import io.swagger.v3.oas.annotations.tags.Tag;
import jakarta.validation.Valid;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PutMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

@RestController
@RequestMapping("/api/v1/me")
@Tag(name = "当前主体与主动触达同意")
public class CustomerController {

    private final CustomerService customerService;

    public CustomerController(CustomerService customerService) {
        this.customerService = customerService;
    }

    @GetMapping
    public MeResponse me(ActorContext actor) {
        return customerService.getMe(actor);
    }

    @GetMapping("/consents")
    public ConsentResponse getConsent(ActorContext actor) {
        return customerService.getConsent(actor.requireCustomerId());
    }

    @PutMapping("/consents")
    public ConsentResponse updateConsent(@Valid @RequestBody ConsentUpdateRequest request, ActorContext actor) {
        return customerService.updateConsent(actor.requireCustomerId(), request);
    }
}
