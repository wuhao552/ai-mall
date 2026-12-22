package com.proactivecommerce.order.application;

import com.proactivecommerce.cart.application.CartForOrder;
import com.proactivecommerce.cart.application.CartLine;
import com.proactivecommerce.cart.application.CartService;
import com.proactivecommerce.catalog.application.CatalogLookupService;
import com.proactivecommerce.catalog.application.ProductImageMapper;
import com.proactivecommerce.catalog.application.VariantSnapshot;
import com.proactivecommerce.common.api.ApiErrorCode;
import com.proactivecommerce.common.api.ApiException;
import com.proactivecommerce.common.api.CursorCodec;
import com.proactivecommerce.common.api.CursorPage;
import com.proactivecommerce.common.api.IdempotencyKeys;
import com.proactivecommerce.common.api.PageQuery;
import com.proactivecommerce.common.outbox.OutboxService;
import com.proactivecommerce.inventory.application.InventoryDeductionResult;
import com.proactivecommerce.inventory.application.InventoryService;
import com.proactivecommerce.order.api.dto.OrderItemResponse;
import com.proactivecommerce.order.api.dto.OrderResponse;
import com.proactivecommerce.order.domain.Order;
import com.proactivecommerce.order.domain.OrderStatus;
import com.proactivecommerce.order.infrastructure.OrderRepository;
import com.proactivecommerce.promotion.application.AppliedPromotion;
import com.proactivecommerce.promotion.application.PromotionService;
import jakarta.persistence.EntityManager;
import jakarta.persistence.PersistenceContext;
import java.time.Instant;
import java.time.format.DateTimeParseException;
import java.util.ArrayList;
import java.util.Comparator;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Optional;
import java.util.UUID;
import java.util.function.Function;
import java.util.regex.Pattern;
import java.util.stream.Collectors;
import org.springframework.data.domain.PageRequest;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

/**
 * Order confirmation is the only transaction that turns a cart into an order,
 * deducts stock, and writes order/cart/inventory outbox events.
 */
@Service
public class OrderService {

    private static final Pattern CANONICAL_UUID = Pattern.compile(
            "^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$");
    private static final String INVENTORY_REASON = "ORDER_DEDUCTION";

    private final OrderRepository orderRepository;
    private final CartService cartService;
    private final InventoryService inventoryService;
    private final CatalogLookupService catalogLookupService;
    private final PromotionService promotionService;
    private final OutboxService outboxService;

    @PersistenceContext
    private EntityManager entityManager;

    public OrderService(OrderRepository orderRepository,
            CartService cartService,
            InventoryService inventoryService,
            CatalogLookupService catalogLookupService,
            PromotionService promotionService,
            OutboxService outboxService) {
        this.orderRepository = orderRepository;
        this.cartService = cartService;
        this.inventoryService = inventoryService;
        this.catalogLookupService = catalogLookupService;
        this.promotionService = promotionService;
        this.outboxService = outboxService;
    }

    @Transactional
    public OrderCreationResult createOrder(UUID customerId, String rawIdempotencyKey) {
        String idempotencyKey = IdempotencyKeys.require(rawIdempotencyKey);
        acquireTransactionLock("order-idempotency:" + idempotencyKey);
        Optional<Order> existing = orderRepository.findByIdempotencyKey(idempotencyKey);
        if (existing.isPresent()) {
            Order order = existing.get();
            if (!order.getCustomerId().equals(customerId)) {
                throw new ApiException(ApiErrorCode.IDEMPOTENCY_CONFLICT,
                        "Idempotency-Key 已被其他主体使用");
            }
            return new OrderCreationResult(toResponse(order), false);
        }

        // Serialize order placement per customer so two different keys cannot
        // both consume the same cart snapshot.
        acquireTransactionLock("order-customer:" + customerId);
        Instant now = Instant.now();
        CartForOrder cart = cartService.loadCartForOrder(customerId);
        if (cart.items().isEmpty()) {
            throw new ApiException(ApiErrorCode.CONFLICT, "购物车为空");
        }

        // Lock stock in a stable variant order to avoid deadlocks between buyers.
        List<CartLine> lockOrder = cart.items().stream()
                .sorted(Comparator.comparing(CartLine::variantId))
                .toList();
        List<InventoryDeductionResult> deductions = new ArrayList<>(lockOrder.size());
        for (CartLine line : lockOrder) {
            deductions.add(inventoryService.deduct(cart.merchantId(), line.variantId(), line.quantity()));
        }

        // Read authoritative price/title after stock rows are locked.
        List<UUID> variantIds = cart.items().stream().map(CartLine::variantId).toList();
        Map<UUID, VariantSnapshot> snapshots = catalogLookupService.getVariants(variantIds).stream()
                .collect(Collectors.toMap(VariantSnapshot::variantId, Function.identity()));
        List<Map<String, Object>> orderItems = new ArrayList<>(cart.items().size());
        long subtotalMinor = 0L;
        for (CartLine line : cart.items()) {
            VariantSnapshot snapshot = snapshots.get(line.variantId());
            if (snapshot == null || !cart.merchantId().equals(snapshot.merchantId())) {
                throw new ApiException(ApiErrorCode.CONFLICT, "商品当前不可售");
            }
            if (!cart.currency().equals(snapshot.currency())) {
                throw new ApiException(ApiErrorCode.CONFLICT, "商品币种与商家币种不一致");
            }
            long lineTotal = multiplyMoney(snapshot.priceMinor(), line.quantity());
            subtotalMinor = addMoney(subtotalMinor, lineTotal);
            Map<String, Object> item = new LinkedHashMap<>();
            item.put("productId", snapshot.productId());
            item.put("variantId", snapshot.variantId());
            item.put("sku", snapshot.sku());
            item.put("productTitle", snapshot.productTitle());
            item.put("variantTitle", snapshot.variantTitle());
            item.put("imageKey", snapshot.imageKey());
            item.put("unitPriceMinor", snapshot.priceMinor());
            item.put("quantity", line.quantity());
            item.put("lineTotalMinor", lineTotal);
            item.put("currency", snapshot.currency());
            orderItems.add(item);
        }

        Optional<AppliedPromotion> promotion = promotionService.chooseBestPromotion(
                cart.merchantId(), subtotalMinor, now);
        long discountMinor = promotion.map(AppliedPromotion::discountMinor).orElse(0L);
        if (discountMinor > subtotalMinor) {
            discountMinor = subtotalMinor;
        }
        long totalMinor = subtotalMinor - discountMinor;

        Order order = new Order(
                UUID.randomUUID(),
                customerId,
                cart.merchantId(),
                OrderStatus.CONFIRMED,
                subtotalMinor,
                discountMinor,
                totalMinor,
                cart.currency(),
                orderItems,
                idempotencyKey);
        orderRepository.save(order);

        emitInventoryEvents(deductions, now);
        emitOrderPlaced(order, now);
        cartService.clearCartAfterOrder(customerId, cart.merchantId(), cart.currency(), now);
        return new OrderCreationResult(toResponse(order), true);
    }

    @Transactional(readOnly = true)
    public CursorPage<OrderResponse> listOrders(UUID customerId, Integer limit, String cursor) {
        PageQuery page = PageQuery.of(limit, cursor);
        OrderCursor decoded = decodeCursor(page.cursor());
        int fetchSize = page.limit() + 1;
        List<Order> orders = decoded == null
                ? orderRepository.findFirstPage(customerId, PageRequest.of(0, fetchSize))
                : orderRepository.findPageAfter(customerId, decoded.createdAt(), decoded.id(),
                        PageRequest.of(0, fetchSize));
        boolean hasMore = orders.size() > page.limit();
        List<Order> pageOrders = hasMore ? orders.subList(0, page.limit()) : orders;
        String nextCursor = null;
        if (hasMore) {
            Order last = pageOrders.get(pageOrders.size() - 1);
            nextCursor = CursorCodec.encode(last.getCreatedAt() + "|" + last.getId());
        }
        List<OrderResponse> items = pageOrders.stream().map(OrderService::toResponse).toList();
        return CursorPage.of(items, nextCursor);
    }

    @Transactional(readOnly = true)
    public OrderResponse getOrder(UUID customerId, UUID orderId) {
        Order order = orderRepository.findByIdAndCustomerId(orderId, customerId)
                .orElseThrow(OrderService::orderNotFound);
        return toResponse(order);
    }

    private void emitInventoryEvents(List<InventoryDeductionResult> deductions, Instant now) {
        for (InventoryDeductionResult deduction : deductions) {
            boolean reachedZero = deduction.previousAvailableQty() > 0 && deduction.availableQty() == 0;
            if (!deduction.thresholdCrossed() && !reachedZero) {
                continue;
            }
            Map<String, Object> data = new LinkedHashMap<>();
            data.put("variantId", deduction.variantId());
            data.put("merchantId", deduction.merchantId());
            data.put("availableQty", deduction.availableQty());
            data.put("previousQty", deduction.previousAvailableQty());
            data.put("safetyStock", deduction.safetyStock());
            data.put("reason", INVENTORY_REASON);
            data.put("occurredAt", now);
            outboxService.append("inventory.level.changed", deduction.merchantId(), null, data);
        }
    }

    private void emitOrderPlaced(Order order, Instant now) {
        Map<String, Object> data = new LinkedHashMap<>();
        data.put("orderId", order.getId());
        data.put("customerId", order.getCustomerId());
        data.put("merchantId", order.getMerchantId());
        data.put("totalMinor", order.getTotalMinor());
        data.put("currency", order.getCurrency());
        data.put("occurredAt", now);
        outboxService.append("order.placed", order.getMerchantId(), order.getCustomerId(), data);
    }

    private void acquireTransactionLock(String key) {
        entityManager.createNativeQuery(
                        "SELECT pg_advisory_xact_lock(hashtextextended(CAST(:key AS text), 0::bigint))")
                .setParameter("key", key)
                .getResultList();
    }

    private static OrderResponse toResponse(Order order) {
        List<OrderItemResponse> items = order.getItems().stream()
                .map(OrderService::toItemResponse)
                .toList();
        return new OrderResponse(
                order.getId(),
                order.getCustomerId(),
                order.getMerchantId(),
                order.getStatus(),
                items,
                order.getSubtotalMinor(),
                order.getDiscountMinor(),
                order.getTotalMinor(),
                order.getCurrency(),
                order.getCreatedAt(),
                order.getConfirmedAt());
    }

    private static OrderItemResponse toItemResponse(Map<String, Object> item) {
        String imageKey = stringValue(item.get("imageKey"));
        String imageUrl = imageKey == null || imageKey.isBlank()
                ? null
                : ProductImageMapper.mediaUrl(imageKey);
        return new OrderItemResponse(
                uuidValue(item.get("productId")),
                uuidValue(item.get("variantId")),
                stringValue(item.get("sku")),
                stringValue(item.get("productTitle")),
                stringValue(item.get("variantTitle")),
                imageUrl,
                longValue(item.get("unitPriceMinor")),
                intValue(item.get("quantity")),
                longValue(item.get("lineTotalMinor")),
                stringValue(item.get("currency")));
    }

    private static UUID uuidValue(Object value) {
        if (value == null) {
            return null;
        }
        return value instanceof UUID uuid ? uuid : UUID.fromString(value.toString());
    }

    private static String stringValue(Object value) {
        return value == null ? null : value.toString();
    }

    private static long longValue(Object value) {
        if (value instanceof Number number) {
            return number.longValue();
        }
        return Long.parseLong(String.valueOf(value));
    }

    private static int intValue(Object value) {
        if (value instanceof Number number) {
            return number.intValue();
        }
        return Integer.parseInt(String.valueOf(value));
    }

    private static long multiplyMoney(long priceMinor, int quantity) {
        try {
            return Math.multiplyExact(priceMinor, (long) quantity);
        } catch (ArithmeticException ex) {
            throw new ApiException(ApiErrorCode.CONFLICT, "订单金额超出可表示范围");
        }
    }

    private static long addMoney(long left, long right) {
        try {
            return Math.addExact(left, right);
        } catch (ArithmeticException ex) {
            throw new ApiException(ApiErrorCode.CONFLICT, "订单金额超出可表示范围");
        }
    }

    private static OrderCursor decodeCursor(String cursor) {
        String decoded = CursorCodec.decode(cursor);
        if (decoded == null) {
            return null;
        }
        int separator = decoded.lastIndexOf('|');
        if (separator <= 0 || separator == decoded.length() - 1) {
            throw invalidCursor();
        }
        String idText = decoded.substring(separator + 1);
        if (!CANONICAL_UUID.matcher(idText).matches()) {
            throw invalidCursor();
        }
        try {
            return new OrderCursor(
                    Instant.parse(decoded.substring(0, separator)),
                    UUID.fromString(idText));
        } catch (DateTimeParseException ex) {
            throw invalidCursor();
        }
    }

    private static ApiException invalidCursor() {
        return new ApiException(ApiErrorCode.VALIDATION_FAILED, "cursor 无效");
    }

    private static ApiException orderNotFound() {
        return new ApiException(ApiErrorCode.NOT_FOUND, "订单不存在");
    }

    private record OrderCursor(Instant createdAt, UUID id) {
    }
}
