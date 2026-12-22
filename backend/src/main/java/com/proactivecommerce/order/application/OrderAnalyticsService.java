package com.proactivecommerce.order.application;

import com.proactivecommerce.order.domain.Order;
import com.proactivecommerce.order.domain.OrderStatus;
import com.proactivecommerce.order.infrastructure.OrderRepository;
import java.time.Instant;
import java.util.ArrayList;
import java.util.Comparator;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.UUID;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

/**
 * Deterministic sales metrics computed from CONFIRMED order snapshots. The
 * time range is inclusive-exclusive and uses orders.created_at.
 */
@Service
@Transactional(readOnly = true)
public class OrderAnalyticsService {

    private final OrderRepository orderRepository;

    public OrderAnalyticsService(OrderRepository orderRepository) {
        this.orderRepository = orderRepository;
    }

    public OrderSalesSummary summarize(UUID merchantId, Instant from, Instant to) {
        List<Order> orders = confirmedOrders(merchantId, from, to);
        long gmv = 0L;
        long units = 0L;
        for (Order order : orders) {
            gmv = Math.addExact(gmv, order.getTotalMinor());
            for (Map<String, Object> item : order.getItems()) {
                units = Math.addExact(units, quantityOf(item));
            }
        }
        return new OrderSalesSummary(gmv, orders.size(), units);
    }

    public List<ProductSalesSummary> productPerformance(UUID merchantId, Instant from, Instant to) {
        Map<UUID, ProductAccumulator> accumulators = new LinkedHashMap<>();
        for (Order order : confirmedOrders(merchantId, from, to)) {
            for (Map<String, Object> item : order.getItems()) {
                UUID productId = uuidValue(item.get("productId"));
                if (productId == null) {
                    continue;
                }
                ProductAccumulator accumulator = accumulators.computeIfAbsent(
                        productId, ignored -> new ProductAccumulator(productId));
                String title = stringValue(item.get("productTitle"));
                if (title != null && !title.isBlank()) {
                    accumulator.productTitle = title;
                }
                accumulator.unitsSold += quantityOf(item);
                accumulator.salesMinor += lineTotalOf(item);
                String currency = stringValue(item.get("currency"));
                if (currency != null) {
                    accumulator.currency = currency;
                } else if (order.getCurrency() != null) {
                    accumulator.currency = order.getCurrency();
                }
            }
        }
        List<ProductSalesSummary> results = new ArrayList<>(accumulators.size());
        for (ProductAccumulator accumulator : accumulators.values()) {
            results.add(new ProductSalesSummary(
                    accumulator.productId,
                    accumulator.productTitle,
                    accumulator.unitsSold,
                    accumulator.salesMinor,
                    accumulator.currency));
        }
        results.sort(Comparator
                .comparingLong(ProductSalesSummary::salesMinor).reversed()
                .thenComparing(Comparator.comparingLong(ProductSalesSummary::unitsSold).reversed())
                .thenComparing(summary -> summary.productId().toString()));
        return List.copyOf(results);
    }

    private List<Order> confirmedOrders(UUID merchantId, Instant from, Instant to) {
        return orderRepository.findForMerchantInRange(merchantId, OrderStatus.CONFIRMED, from, to);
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

    private static long quantityOf(Map<String, Object> item) {
        Object value = item.get("quantity");
        if (value instanceof Number number) {
            return number.longValue();
        }
        return Long.parseLong(String.valueOf(value));
    }

    private static long lineTotalOf(Map<String, Object> item) {
        Object value = item.get("lineTotalMinor");
        if (value instanceof Number number) {
            return number.longValue();
        }
        return Long.parseLong(String.valueOf(value));
    }

    private static final class ProductAccumulator {
        private final UUID productId;
        private String productTitle;
        private long unitsSold;
        private long salesMinor;
        private String currency;

        private ProductAccumulator(UUID productId) {
            this.productId = productId;
        }
    }
}
