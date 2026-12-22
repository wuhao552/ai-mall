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
@RequestMapping("/api/v1/orders")
@Tag(name = "订单")
public class OrderController {

    private final OrderService orderService;

    public OrderController(OrderService orderService) {
        this.orderService = orderService;
    }

    @PostMapping
    public ResponseEntity<OrderResponse> createOrder(
            @RequestHeader(value = CommonHeaders.IDEMPOTENCY_KEY, required = false) String idempotencyKey,
            ActorContext actor) {
        OrderCreationResult result = orderService.createOrder(actor.requireCustomerId(), idempotencyKey);
        return ResponseEntity.status(result.created() ? HttpStatus.CREATED : HttpStatus.OK)
                .body(result.order());
    }

    @GetMapping
    public CursorPage<OrderResponse> listOrders(
            @RequestParam(required = false) Integer limit,
            @RequestParam(required = false) String cursor,
            ActorContext actor) {
        return orderService.listOrders(actor.requireCustomerId(), limit, cursor);
    }

    @GetMapping("/{orderId}")
    public OrderResponse getOrder(@PathVariable UUID orderId, ActorContext actor) {
        return orderService.getOrder(actor.requireCustomerId(), orderId);
    }
}
