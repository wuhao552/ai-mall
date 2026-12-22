package com.proactivecommerce.cart.application;

import com.proactivecommerce.cart.api.dto.AddCartItemRequest;
import com.proactivecommerce.cart.api.dto.AppliedPromotionResponse;
import com.proactivecommerce.cart.api.dto.CartItemResponse;
import com.proactivecommerce.cart.api.dto.CartResponse;
import com.proactivecommerce.cart.api.dto.CheckoutHandoffResponse;
import com.proactivecommerce.cart.api.dto.UpdateCartItemRequest;
import com.proactivecommerce.cart.domain.CartItem;
import com.proactivecommerce.cart.infrastructure.CartItemRepository;
import com.proactivecommerce.catalog.application.CatalogLookupService;
import com.proactivecommerce.catalog.application.ProductImageMapper;
import com.proactivecommerce.catalog.application.VariantSnapshot;
import com.proactivecommerce.catalog.domain.ProductStatus;
import com.proactivecommerce.catalog.domain.VariantStatus;
import com.proactivecommerce.common.api.ApiErrorCode;
import com.proactivecommerce.common.api.ApiException;
import com.proactivecommerce.common.api.FieldViolation;
import com.proactivecommerce.common.outbox.OutboxService;
import com.proactivecommerce.customer.application.CustomerService;
import com.proactivecommerce.merchant.application.MerchantQueryService;
import com.proactivecommerce.promotion.application.AppliedPromotion;
import com.proactivecommerce.promotion.application.PromotionService;
import java.time.Instant;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Optional;
import java.util.UUID;
import java.util.function.Function;
import java.util.stream.Collectors;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

/**
 * Current cart is the aggregate of a customer's cart_items; there is no cart
 * header row. Amounts come from the current catalog and promotion rules only.
 */
@Service
public class CartService {

    private static final String REASON_ITEM_ADDED = "ITEM_ADDED";
    private static final String REASON_ITEM_QUANTITY_UPDATED = "ITEM_QUANTITY_UPDATED";
    private static final String REASON_ITEM_REMOVED = "ITEM_REMOVED";
    private static final String REASON_ORDER_PLACED = "ORDER_PLACED";

    private final CartItemRepository cartItemRepository;
    private final CatalogLookupService catalogLookupService;
    private final PromotionService promotionService;
    private final MerchantQueryService merchantQueryService;
    private final CustomerService customerService;
    private final OutboxService outboxService;
    private final String frontendBaseUrl;

    public CartService(CartItemRepository cartItemRepository,
            CatalogLookupService catalogLookupService,
            PromotionService promotionService,
            MerchantQueryService merchantQueryService,
            CustomerService customerService,
            OutboxService outboxService,
            @Value("${app.frontend.base-url:${FRONTEND_BASE_URL:http://localhost:5173}}")
            String frontendBaseUrl) {
        this.cartItemRepository = cartItemRepository;
        this.catalogLookupService = catalogLookupService;
        this.promotionService = promotionService;
        this.merchantQueryService = merchantQueryService;
        this.customerService = customerService;
        this.outboxService = outboxService;
        this.frontendBaseUrl = frontendBaseUrl;
    }

    @Transactional(readOnly = true)
    public CartResponse getCart(UUID customerId) {
        CartContext context = context(customerId);
        return buildCart(customerId, context, Instant.now());
    }

    @Transactional
    public CartResponse addItem(UUID customerId, AddCartItemRequest request) {
        validateRequest(request);
        int quantity = requireQuantity(request.quantity());
        CartContext context = context(customerId);
        VariantSnapshot variant = requireSellableVariant(request.variantId(), context);
        Optional<CartItem> existing = cartItemRepository.findByCustomerIdAndVariantId(
                customerId, request.variantId());
        int newQuantity = Math.addExact(existing.map(CartItem::getQuantity).orElse(0), quantity);
        if (newQuantity > variant.availableQty()) {
            throw new ApiException(ApiErrorCode.CONFLICT, "库存不足");
        }
        if (existing.isPresent()) {
            existing.get().setQuantity(newQuantity);
        } else {
            cartItemRepository.save(new CartItem(
                    UUID.randomUUID(), customerId, context.merchantId(), request.variantId(), newQuantity));
        }
        Instant now = Instant.now();
        CartResponse cart = buildCart(customerId, context, now);
        emitCartUpdated(customerId, context, cart, REASON_ITEM_ADDED, now);
        return cart;
    }

    @Transactional
    public CartResponse updateItem(UUID customerId, UUID itemId, UpdateCartItemRequest request) {
        if (request == null) {
            throw validation("请求体不能为空", "quantity", "不能为空");
        }
        int quantity = requireQuantity(request.quantity());
        CartContext context = context(customerId);
        CartItem item = cartItemRepository.findByIdAndCustomerId(itemId, customerId)
                .orElseThrow(CartService::cartItemNotFound);
        VariantSnapshot variant = requireSellableVariant(item.getVariantId(), context);
        if (quantity > variant.availableQty()) {
            throw new ApiException(ApiErrorCode.CONFLICT, "库存不足");
        }
        if (item.getQuantity() != quantity) {
            item.setQuantity(quantity);
            Instant now = Instant.now();
            CartResponse cart = buildCart(customerId, context, now);
            emitCartUpdated(customerId, context, cart, REASON_ITEM_QUANTITY_UPDATED, now);
            return cart;
        }
        return buildCart(customerId, context, Instant.now());
    }

    @Transactional
    public CartResponse removeItem(UUID customerId, UUID itemId) {
        CartContext context = context(customerId);
        CartItem item = cartItemRepository.findByIdAndCustomerId(itemId, customerId)
                .orElseThrow(CartService::cartItemNotFound);
        cartItemRepository.delete(item);
        Instant now = Instant.now();
        CartResponse cart = buildCart(customerId, context, now);
        emitCartUpdated(customerId, context, cart, REASON_ITEM_REMOVED, now);
        return cart;
    }

    @Transactional(readOnly = true)
    public CheckoutHandoffResponse createCheckoutHandoff(UUID customerId) {
        // Validate that the customer exists without touching cart or stock.
        customerService.getMerchantId(customerId);
        String base = frontendBaseUrl == null ? "" : frontendBaseUrl.trim();
        if (base.isEmpty()) {
            base = "http://localhost:5173";
        }
        while (base.endsWith("/")) {
            base = base.substring(0, base.length() - 1);
        }
        return new CheckoutHandoffResponse(base + "/checkout");
    }

    /**
     * Read-only cart contents for order placement; prices are intentionally
     * not trusted here. OrderService locks stock and reads fresh snapshots.
     */
    @Transactional(readOnly = true)
    public CartForOrder loadCartForOrder(UUID customerId) {
        CartContext context = context(customerId);
        List<CartLine> lines = cartItemRepository.findByCustomerIdOrderByCreatedAtAscIdAsc(customerId)
                .stream()
                .map(item -> new CartLine(item.getId(), item.getVariantId(), item.getQuantity()))
                .toList();
        return new CartForOrder(customerId, context.merchantId(), context.currency(), lines);
    }

    /**
     * Clears the customer's cart after a successful order and writes the
     * ORDER_PLACED cart.updated event in the same order transaction.
     */
    @Transactional
    public void clearCartAfterOrder(UUID customerId, UUID merchantId, String currency, Instant now) {
        cartItemRepository.deleteByCustomerId(customerId);
        Map<String, Object> data = new LinkedHashMap<>();
        data.put("customerId", customerId);
        data.put("merchantId", merchantId);
        data.put("itemCount", 0);
        data.put("totalQuantity", 0);
        data.put("subtotalMinor", 0L);
        data.put("currency", currency);
        data.put("reason", REASON_ORDER_PLACED);
        data.put("updatedAt", now);
        outboxService.append("cart.updated", merchantId, customerId, data);
    }

    private CartResponse buildCart(UUID customerId, CartContext context, Instant now) {
        List<CartItem> cartItems =
                cartItemRepository.findByCustomerIdOrderByCreatedAtAscIdAsc(customerId);
        if (cartItems.isEmpty()) {
            return new CartResponse(customerId, context.merchantId(), List.of(), 0, 0, 0L, 0L, 0L,
                    context.currency(), null);
        }
        List<UUID> variantIds = cartItems.stream().map(CartItem::getVariantId).toList();
        Map<UUID, VariantSnapshot> snapshots = catalogLookupService.getVariants(variantIds).stream()
                .collect(Collectors.toMap(VariantSnapshot::variantId, Function.identity()));

        List<CartItemResponse> items = new ArrayList<>(cartItems.size());
        long subtotal = 0L;
        int totalQuantity = 0;
        for (CartItem item : cartItems) {
            VariantSnapshot snapshot = snapshots.get(item.getVariantId());
            if (snapshot == null) {
                throw new ApiException(ApiErrorCode.NOT_FOUND, "购物车商品规格不存在");
            }
            if (!context.merchantId().equals(snapshot.merchantId())) {
                throw new ApiException(ApiErrorCode.CONFLICT, "购物车包含不可用商品");
            }
            if (!context.currency().equals(snapshot.currency())) {
                throw new ApiException(ApiErrorCode.CONFLICT, "购物车包含与商家币种不一致的商品");
            }
            long lineTotal = multiplyMoney(snapshot.priceMinor(), item.getQuantity());
            subtotal = addMoney(subtotal, lineTotal);
            totalQuantity = Math.addExact(totalQuantity, item.getQuantity());
            boolean available = snapshot.productStatus() == ProductStatus.ACTIVE
                    && snapshot.variantStatus() == VariantStatus.ACTIVE
                    && snapshot.availableQty() >= item.getQuantity();
            items.add(new CartItemResponse(
                    item.getId(),
                    item.getVariantId(),
                    snapshot.productId(),
                    snapshot.productTitle(),
                    snapshot.variantTitle(),
                    snapshot.sku(),
                    new LinkedHashMap<>(snapshot.attributes()),
                    imageUrl(snapshot.imageKey()),
                    snapshot.priceMinor(),
                    snapshot.currency(),
                    item.getQuantity(),
                    lineTotal,
                    available,
                    snapshot.availableQty()));
        }
        Optional<AppliedPromotion> generated = promotionService.chooseBestPromotion(
                context.merchantId(), subtotal, now);
        long discount = generated.map(AppliedPromotion::discountMinor).orElse(0L);
        if (discount > subtotal) {
            discount = subtotal;
        }
        long total = subtotal - discount;
        AppliedPromotionResponse promotion = generated
                .map(applied -> new AppliedPromotionResponse(
                        applied.promotionId(), applied.name(), applied.type(), applied.discountMinor()))
                .orElse(null);
        return new CartResponse(
                customerId,
                context.merchantId(),
                items,
                items.size(),
                totalQuantity,
                subtotal,
                discount,
                total,
                context.currency(),
                promotion);
    }

    private CartContext context(UUID customerId) {
        UUID merchantId = customerService.getMerchantId(customerId);
        String currency = merchantQueryService.getStore(merchantId).currency();
        return new CartContext(merchantId, currency);
    }

    private VariantSnapshot requireSellableVariant(UUID variantId, CartContext context) {
        VariantSnapshot variant;
        try {
            variant = catalogLookupService.getVariant(variantId);
        } catch (ApiException ex) {
            if (ex.getCode() == ApiErrorCode.NOT_FOUND) {
                throw new ApiException(ApiErrorCode.NOT_FOUND, "商品规格不存在");
            }
            throw ex;
        }
        if (!context.merchantId().equals(variant.merchantId())) {
            throw new ApiException(ApiErrorCode.NOT_FOUND, "商品规格不存在");
        }
        if (variant.productStatus() != ProductStatus.ACTIVE || variant.variantStatus() != VariantStatus.ACTIVE) {
            throw new ApiException(ApiErrorCode.CONFLICT, "商品当前不可售");
        }
        if (!context.currency().equals(variant.currency())) {
            throw new ApiException(ApiErrorCode.CONFLICT, "商品币种与商家币种不一致");
        }
        if (variant.availableQty() <= 0) {
            throw new ApiException(ApiErrorCode.CONFLICT, "库存不足");
        }
        return variant;
    }

    private void emitCartUpdated(UUID customerId, CartContext context, CartResponse cart, String reason,
            Instant now) {
        Map<String, Object> data = new LinkedHashMap<>();
        data.put("customerId", customerId);
        data.put("merchantId", context.merchantId());
        data.put("itemCount", cart.itemCount());
        data.put("totalQuantity", cart.totalQuantity());
        data.put("subtotalMinor", cart.subtotalMinor());
        data.put("currency", cart.currency());
        data.put("reason", reason);
        data.put("updatedAt", now);
        outboxService.append("cart.updated", context.merchantId(), customerId, data);
    }

    private static String imageUrl(String imageKey) {
        if (imageKey == null || imageKey.isBlank()) {
            return null;
        }
        return ProductImageMapper.mediaUrl(imageKey);
    }

    private static long addMoney(long left, long right) {
        try {
            return Math.addExact(left, right);
        } catch (ArithmeticException ex) {
            throw new ApiException(ApiErrorCode.CONFLICT, "购物车金额超出可表示范围");
        }
    }

    private static long multiplyMoney(long priceMinor, int quantity) {
        try {
            return Math.multiplyExact(priceMinor, (long) quantity);
        } catch (ArithmeticException ex) {
            throw new ApiException(ApiErrorCode.CONFLICT, "购物车金额超出可表示范围");
        }
    }

    private static void validateRequest(AddCartItemRequest request) {
        if (request == null) {
            throw validation("请求体不能为空", "variantId", "不能为空");
        }
        if (request.variantId() == null) {
            throw validation("variantId 不能为空", "variantId", "不能为空");
        }
    }

    private static int requireQuantity(Integer quantity) {
        if (quantity == null || quantity <= 0) {
            throw validation("quantity 必须大于 0", "quantity", "必须大于 0");
        }
        return quantity;
    }

    private static ApiException validation(String detail, String field, String message) {
        return ApiException.validation(detail, List.of(new FieldViolation(field, message)));
    }

    private static ApiException cartItemNotFound() {
        return new ApiException(ApiErrorCode.NOT_FOUND, "购物车条目不存在");
    }

    private record CartContext(UUID merchantId, String currency) {
    }
}
