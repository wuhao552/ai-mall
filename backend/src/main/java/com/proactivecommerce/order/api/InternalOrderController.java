package com.proactivecommerce.order.api;

import com.proactivecommerce.common.api.CursorPage;
import com.proactivecommerce.common.security.ActorContext;
import com.proactivecommerce.common.web.CommonHeaders;
import com.proactivecommerce.order.api.dto.OrderResponse;
import com.proactivecommerce.order.application.OrderCreationResult;
import com.proactivecommerce.order.application.OrderService;
import io.swagger.v3.oas.annotations.tags.Tag;
import java.util.UUID;
import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestHeader;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;

@RestController
@RequestMapping("/internal/v1")
@Tag(name = "内部订单工具")
public class InternalOrderController {

    private final OrderService orderService;

    public InternalOrderController(OrderService orderService) {
        this.orderService = orderService;
    }

    @PostMapping("/customers/{customerId}/orders")
    public ResponseEntity<OrderResponse> createOrder(@PathVariable UUID customerId,
            @RequestHeader(value = CommonHeaders.IDEMPOTENCY_KEY, required = false) String idempotencyKey,
            ActorContext actor) {
        actor.requireCustomer(customerId);
        OrderCreationResult result = orderService.createOrder(customerId, idempotencyKey);
        return ResponseEntity.status(result.created() ? HttpStatus.CREATED : HttpStatus.OK)
                .body(result.order());
    }

    @GetMapping("/customers/{customerId}/orders")
    public CursorPage<OrderResponse> listOrders(@PathVariable UUID customerId,
            @RequestParam(required = false) Integer limit,
            @RequestParam(required = false) String cursor,
            ActorContext actor) {
        actor.requireCustomer(customerId);
        return orderService.listOrders(customerId, limit, cursor);
    }

    @GetMapping("/orders/{orderId}")
    public OrderResponse getOrder(@PathVariable UUID orderId, ActorContext actor) {
        return orderService.getOrder(actor.requireCustomerId(), orderId);
    }
}
