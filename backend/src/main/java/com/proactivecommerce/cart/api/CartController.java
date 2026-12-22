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
@RequestMapping("/api/v1/cart")
@Tag(name = "购物车")
public class CartController {

    private final CartService cartService;

    public CartController(CartService cartService) {
        this.cartService = cartService;
    }

    @GetMapping
    public CartResponse getCart(ActorContext actor) {
        return cartService.getCart(actor.requireCustomerId());
    }

    @PostMapping("/items")
    public CartResponse addItem(@Valid @RequestBody AddCartItemRequest request, ActorContext actor) {
        return cartService.addItem(actor.requireCustomerId(), request);
    }

    @PatchMapping("/items/{itemId}")
    public CartResponse updateItem(@PathVariable UUID itemId,
            @Valid @RequestBody UpdateCartItemRequest request, ActorContext actor) {
        return cartService.updateItem(actor.requireCustomerId(), itemId, request);
    }

    @DeleteMapping("/items/{itemId}")
    public CartResponse removeItem(@PathVariable UUID itemId, ActorContext actor) {
        return cartService.removeItem(actor.requireCustomerId(), itemId);
    }

    @PostMapping("/checkout-handoff")
    public CheckoutHandoffResponse checkoutHandoff(ActorContext actor) {
        return cartService.createCheckoutHandoff(actor.requireCustomerId());
    }
}
