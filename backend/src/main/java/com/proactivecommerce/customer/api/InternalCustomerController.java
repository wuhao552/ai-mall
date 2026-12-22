package com.proactivecommerce.customer.api;

import com.proactivecommerce.common.security.ActorContext;
import com.proactivecommerce.customer.api.dto.CustomerContextResponse;
import com.proactivecommerce.customer.application.CustomerService;
import io.swagger.v3.oas.annotations.tags.Tag;
import java.util.UUID;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

@RestController
@RequestMapping("/internal/v1/customers/{customerId}")
@Tag(name = "内部客户上下文")
public class InternalCustomerController {

    private final CustomerService customerService;

    public InternalCustomerController(CustomerService customerService) {
        this.customerService = customerService;
    }

    @GetMapping("/context")
    public CustomerContextResponse context(@PathVariable UUID customerId, ActorContext actor) {
        actor.requireCustomer(customerId);
        return customerService.getCustomerContext(customerId);
    }
}
