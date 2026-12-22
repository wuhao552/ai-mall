package com.proactivecommerce.cart.api;

import com.proactivecommerce.cart.api.dto.AddCartItemRequest;
import com.proactivecommerce.cart.api.dto.CartResponse;
import com.proactivecommerce.cart.api.dto.CheckoutHandoffResponse;
import com.proactivecommerce.cart.api.dto.UpdateCartItemRequest;
import com.proactivecommerce.cart.application.CartService;
import com.proactivecommerce.common.security.ActorContext;
import io.swagger.v3.oas.annotations.tags.Tag;
import jakarta.validation.Valid;
import java.util.UUID;
import org.springframework.web.bind.annotation.DeleteMapping;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PatchMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

@RestController
@RequestMapping("/internal/v1/customers/{customerId}/cart")
@Tag(name = "内部购物车工具")
public class InternalCartController {

    private final CartService cartService;

    public InternalCartController(CartService cartService) {
        this.cartService = cartService;
    }

    @GetMapping
    public CartResponse getCart(@PathVariable UUID customerId, ActorContext actor) {
        actor.requireCustomer(customerId);
        return cartService.getCart(customerId);
    }

    @PostMapping("/items")
    public CartResponse addItem(@PathVariable UUID customerId,
            @Valid @RequestBody AddCartItemRequest request, ActorContext actor) {
        actor.requireCustomer(customerId);
        return cartService.addItem(customerId, request);
    }

    @PatchMapping("/items/{itemId}")
    public CartResponse updateItem(@PathVariable UUID customerId, @PathVariable UUID itemId,
            @Valid @RequestBody UpdateCartItemRequest request, ActorContext actor) {
        actor.requireCustomer(customerId);
        return cartService.updateItem(customerId, itemId, request);
    }

    @DeleteMapping("/items/{itemId}")
    public CartResponse removeItem(@PathVariable UUID customerId, @PathVariable UUID itemId,
            ActorContext actor) {
        actor.requireCustomer(customerId);
        return cartService.removeItem(customerId, itemId);
    }

    @PostMapping("/checkout-handoff")
    public CheckoutHandoffResponse checkoutHandoff(@PathVariable UUID customerId, ActorContext actor) {
        actor.requireCustomer(customerId);
        return cartService.createCheckoutHandoff(customerId);
    }
}
