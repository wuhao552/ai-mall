package com.proactivecommerce.cart;

import static org.assertj.core.api.Assertions.assertThat;
import static org.hamcrest.Matchers.nullValue;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.delete;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.patch;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

import com.jayway.jsonpath.JsonPath;
import com.proactivecommerce.cart.infrastructure.CartItemRepository;
import com.proactivecommerce.catalog.domain.Product;
import com.proactivecommerce.catalog.domain.ProductStatus;
import com.proactivecommerce.catalog.domain.ProductVariant;
import com.proactivecommerce.catalog.domain.VariantStatus;
import com.proactivecommerce.catalog.infrastructure.ProductRepository;
import com.proactivecommerce.catalog.infrastructure.ProductVariantRepository;
import com.proactivecommerce.common.outbox.OutboxEvent;
import com.proactivecommerce.common.outbox.OutboxEventRepository;
import com.proactivecommerce.customer.domain.Customer;
import com.proactivecommerce.customer.infrastructure.CustomerRepository;
import com.proactivecommerce.merchant.domain.Merchant;
import com.proactivecommerce.merchant.infrastructure.MerchantRepository;
import com.proactivecommerce.order.domain.Order;
import com.proactivecommerce.order.infrastructure.OrderRepository;
import com.proactivecommerce.promotion.domain.MarketingItem;
import com.proactivecommerce.promotion.domain.MarketingItemKind;
import com.proactivecommerce.promotion.domain.MarketingItemStatus;
import com.proactivecommerce.promotion.infrastructure.MarketingItemRepository;
import java.nio.charset.StandardCharsets;
import java.sql.Connection;
import java.sql.DriverManager;
import java.sql.SQLException;
import java.sql.Statement;
import java.time.Instant;
import java.time.temporal.ChronoUnit;
import java.util.List;
import java.util.Map;
import java.util.UUID;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.Future;
import java.util.concurrent.TimeUnit;
import org.junit.jupiter.api.AfterAll;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.webmvc.test.autoconfigure.AutoConfigureMockMvc;
import org.springframework.http.MediaType;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.test.context.ActiveProfiles;
import org.springframework.test.context.DynamicPropertyRegistry;
import org.springframework.test.context.DynamicPropertySource;
import org.springframework.test.web.servlet.MockMvc;
import org.springframework.test.web.servlet.MvcResult;
import org.springframework.test.web.servlet.request.MockHttpServletRequestBuilder;

/**
 * T-08 integration tests: cart calculations, promotion selection, checkout
 * handoff, order idempotency, atomic stock deduction, outbox events, rollback,
 * concurrent last-unit purchases and internal tool endpoints.
 */
@SpringBootTest
@AutoConfigureMockMvc
@ActiveProfiles("local")
class CartOrderPromotionIT {

    private static final String CUSTOMER_HEADER = "X-Demo-Customer-Id";
    private static final String MERCHANT_HEADER = "X-Demo-Merchant-Id";
    private static final String INTERNAL_TOKEN_HEADER = "X-Internal-Token";
    private static final String IDEMPOTENCY_KEY_HEADER = "Idempotency-Key";

    private static final String BASE_URL = requireEnv("COMMERCE_TEST_DATABASE_URL");
    private static final String USERNAME = requireEnv("COMMERCE_TEST_DATABASE_USERNAME");
    private static final String PASSWORD = requireEnv("COMMERCE_TEST_DATABASE_PASSWORD");
    private static final String BACKEND_TOKEN = requireEnv("INTERNAL_BACKEND_TOKEN");
    private static final String EXPECTED_DATABASE = databaseName(BASE_URL);
    private static final String SCHEMA = "it_" + UUID.randomUUID().toString().replace("-", "").substring(0, 12);

    static {
        if ("commerce".equals(EXPECTED_DATABASE) || "agent".equals(EXPECTED_DATABASE)) {
            throw new ExceptionInInitializerError(
                    "Integration tests must not run against the business database: " + EXPECTED_DATABASE);
        }
        try (Connection connection = DriverManager.getConnection(BASE_URL, USERNAME, PASSWORD);
                Statement statement = connection.createStatement()) {
            statement.execute("CREATE SCHEMA " + SCHEMA);
        } catch (SQLException ex) {
            throw new ExceptionInInitializerError(ex);
        }
    }

    @DynamicPropertySource
    static void testProperties(DynamicPropertyRegistry registry) {
        registry.add("spring.datasource.url", CartOrderPromotionIT::jdbcUrlWithSchema);
        registry.add("spring.datasource.username", () -> USERNAME);
        registry.add("spring.datasource.password", () -> PASSWORD);
        registry.add("spring.flyway.schemas", () -> SCHEMA);
        registry.add("spring.flyway.default-schema", () -> SCHEMA);
        registry.add("spring.flyway.create-schemas", () -> "false");
        registry.add("spring.jpa.properties.hibernate.default_schema", () -> SCHEMA);
        registry.add("app.outbox.poll-interval-ms", () -> "3600000");
        registry.add("app.outbox.initial-delay-ms", () -> "3600000");
        registry.add("app.frontend.base-url", () -> "http://frontend.test");
    }

    @Autowired
    private MockMvc mockMvc;

    @Autowired
    private JdbcTemplate jdbcTemplate;

    @Autowired
    private MerchantRepository merchantRepository;

    @Autowired
    private CustomerRepository customerRepository;

    @Autowired
    private ProductRepository productRepository;

    @Autowired
    private ProductVariantRepository variantRepository;

    @Autowired
    private MarketingItemRepository marketingItemRepository;

    @Autowired
    private CartItemRepository cartItemRepository;

    @Autowired
    private OrderRepository orderRepository;

    @Autowired
    private OutboxEventRepository outboxEventRepository;

    @AfterAll
    static void tearDown() {
        try (Connection connection = DriverManager.getConnection(BASE_URL, USERNAME, PASSWORD);
                Statement statement = connection.createStatement()) {
            statement.execute("DROP SCHEMA IF EXISTS " + SCHEMA + " CASCADE");
        } catch (SQLException ex) {
            throw new IllegalStateException("Failed to drop integration test schema " + SCHEMA, ex);
        }
    }

    @BeforeEach
    void resetState() {
        assertThat(jdbcTemplate.queryForObject("SELECT current_database()", String.class))
                .isEqualTo(EXPECTED_DATABASE);
        assertThat(jdbcTemplate.queryForObject("SELECT current_schema()", String.class))
                .isEqualTo(SCHEMA);
        jdbcTemplate.execute("TRUNCATE TABLE merchants CASCADE");
    }

    @Test
    void cartMutationsUseServerPricesAndWriteMinimalEvents() throws Exception {
        Merchant merchant = saveMerchant("购物车商家");
        Customer customer = saveCustomer(merchant);
        Product product = saveProduct(merchant, "购物车商品", "products/cart-test.webp");
        ProductVariant first = saveVariant(product, "SKU-CART-1", 15000, 10, 3, VariantStatus.ACTIVE);
        ProductVariant second = saveVariant(product, "SKU-CART-2", 8000, 5, 1, VariantStatus.ACTIVE);
        String customerId = customer.getId().toString();

        mockMvc.perform(get("/api/v1/cart").header(CUSTOMER_HEADER, customerId))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.customerId").value(customerId))
                .andExpect(jsonPath("$.merchantId").value(merchant.getId().toString()))
                .andExpect(jsonPath("$.items.length()").value(0))
                .andExpect(jsonPath("$.itemCount").value(0))
                .andExpect(jsonPath("$.totalQuantity").value(0))
                .andExpect(jsonPath("$.subtotalMinor").value(0))
                .andExpect(jsonPath("$.discountMinor").value(0))
                .andExpect(jsonPath("$.totalMinor").value(0))
                .andExpect(jsonPath("$.currency").value("CNY"))
                .andExpect(jsonPath("$.promotion").value(nullValue()));

        MvcResult firstAdd = addToCartWithFakePrice(customer.getId(), first.getId(), 2);
        assertThat(firstAdd.getResponse().getStatus()).isEqualTo(200);
        mockMvc.perform(get("/api/v1/cart").header(CUSTOMER_HEADER, customerId))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.items.length()").value(1))
                .andExpect(jsonPath("$.items[0].id").exists())
                .andExpect(jsonPath("$.items[0].variantId").value(first.getId().toString()))
                .andExpect(jsonPath("$.items[0].productId").value(product.getId().toString()))
                .andExpect(jsonPath("$.items[0].productTitle").value("购物车商品"))
                .andExpect(jsonPath("$.items[0].variantTitle").value("规格 SKU-CART-1"))
                .andExpect(jsonPath("$.items[0].sku").value("SKU-CART-1"))
                .andExpect(jsonPath("$.items[0].imageUrl").value("/media/products/cart-test.webp"))
                .andExpect(jsonPath("$.items[0].unitPriceMinor").value(15000))
                .andExpect(jsonPath("$.items[0].currency").value("CNY"))
                .andExpect(jsonPath("$.items[0].quantity").value(2))
                .andExpect(jsonPath("$.items[0].lineTotalMinor").value(30000))
                .andExpect(jsonPath("$.items[0].available").value(true))
                .andExpect(jsonPath("$.items[0].availableQty").value(10))
                .andExpect(jsonPath("$.itemCount").value(1))
                .andExpect(jsonPath("$.totalQuantity").value(2))
                .andExpect(jsonPath("$.subtotalMinor").value(30000))
                .andExpect(jsonPath("$.discountMinor").value(0))
                .andExpect(jsonPath("$.totalMinor").value(30000));
        String firstItemId = JsonPath.read(responseBody(firstAdd), "$.items[0].id");
        assertThat(cartItemRepository.findByCustomerIdAndVariantId(customer.getId(), first.getId()))
                .isPresent().get().extracting("quantity").isEqualTo(2);

        List<OutboxEvent> events = eventsByType("cart.updated");
        assertThat(events).hasSize(1);
        OutboxEvent firstEvent = events.get(0);
        assertThat(firstEvent.getMerchantId()).isEqualTo(merchant.getId());
        assertThat(firstEvent.getCustomerId()).isEqualTo(customer.getId());
        assertThat(firstEvent.getStatus().name()).isEqualTo("PENDING");
        assertThat(firstEvent.getPayload().keySet()).containsExactlyInAnyOrder(
                "customerId", "merchantId", "itemCount", "totalQuantity", "subtotalMinor",
                "currency", "reason", "updatedAt");
        assertThat(payloadText(firstEvent, "customerId")).isEqualTo(customerId);
        assertThat(payloadText(firstEvent, "merchantId")).isEqualTo(merchant.getId().toString());
        assertThat(payloadNumber(firstEvent, "itemCount")).isEqualTo(1);
        assertThat(payloadNumber(firstEvent, "totalQuantity")).isEqualTo(2);
        assertThat(payloadNumber(firstEvent, "subtotalMinor")).isEqualTo(30000);
        assertThat(payloadText(firstEvent, "currency")).isEqualTo("CNY");
        assertThat(payloadText(firstEvent, "reason")).isEqualTo("ITEM_ADDED");
        assertThat(firstEvent.getPayload().get("updatedAt")).isNotNull();

        addToCartWithFakePrice(customer.getId(), first.getId(), 1);
        mockMvc.perform(get("/api/v1/cart").header(CUSTOMER_HEADER, customerId))
                .andExpect(jsonPath("$.items[0].quantity").value(3))
                .andExpect(jsonPath("$.subtotalMinor").value(45000))
                .andExpect(jsonPath("$.totalMinor").value(45000));
        assertThat(eventsByType("cart.updated")).hasSize(2);

        MvcResult patched = mockMvc.perform(patch("/api/v1/cart/items/{itemId}", firstItemId)
                        .header(CUSTOMER_HEADER, customerId)
                        .contentType(MediaType.APPLICATION_JSON)
                        .content("""
                                {"quantity":5,"priceMinor":1,"unitPriceMinor":1}
                                """))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.items[0].quantity").value(5))
                .andExpect(jsonPath("$.items[0].lineTotalMinor").value(75000))
                .andExpect(jsonPath("$.totalQuantity").value(5))
                .andExpect(jsonPath("$.subtotalMinor").value(75000))
                .andReturn();
        assertThat(patched.getResponse().getStatus()).isEqualTo(200);
        assertThat(eventsByType("cart.updated")).hasSize(3);
        assertThat(eventsByReason("cart.updated", "ITEM_QUANTITY_UPDATED")).hasSize(1);

        mockMvc.perform(patch("/api/v1/cart/items/{itemId}", firstItemId)
                        .header(CUSTOMER_HEADER, customerId)
                        .contentType(MediaType.APPLICATION_JSON)
                        .content("""
                                {"quantity":5}
                                """))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.items[0].quantity").value(5));
        assertThat(eventsByType("cart.updated")).hasSize(3);

        mockMvc.perform(patch("/api/v1/cart/items/{itemId}", firstItemId)
                        .header(CUSTOMER_HEADER, customerId)
                        .contentType(MediaType.APPLICATION_JSON)
                        .content("""
                                {"quantity":11}
                                """))
                .andExpect(status().isConflict())
                .andExpect(jsonPath("$.code").value("CONFLICT"));
        assertThat(eventsByType("cart.updated")).hasSize(3);
        assertThat(cartItemRepository.findByIdAndCustomerId(
                UUID.fromString(firstItemId), customer.getId()).orElseThrow().getQuantity()).isEqualTo(5);

        addToCartWithFakePrice(customer.getId(), second.getId(), 1);
        mockMvc.perform(get("/api/v1/cart").header(CUSTOMER_HEADER, customerId))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.items.length()").value(2))
                .andExpect(jsonPath("$.itemCount").value(2))
                .andExpect(jsonPath("$.totalQuantity").value(6))
                .andExpect(jsonPath("$.subtotalMinor").value(83000))
                .andExpect(jsonPath("$.totalMinor").value(83000));
        assertThat(eventsByType("cart.updated")).hasSize(4);

        mockMvc.perform(delete("/api/v1/cart/items/{itemId}", firstItemId)
                        .header(CUSTOMER_HEADER, customerId))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.items.length()").value(1))
                .andExpect(jsonPath("$.items[0].variantId").value(second.getId().toString()))
                .andExpect(jsonPath("$.itemCount").value(1))
                .andExpect(jsonPath("$.totalQuantity").value(1))
                .andExpect(jsonPath("$.subtotalMinor").value(8000))
                .andExpect(jsonPath("$.totalMinor").value(8000));
        assertThat(eventsByType("cart.updated")).hasSize(5);
        assertThat(eventsByReason("cart.updated", "ITEM_REMOVED")).hasSize(1);

        mockMvc.perform(delete("/api/v1/cart/items/{itemId}", firstItemId)
                        .header(CUSTOMER_HEADER, customerId))
                .andExpect(status().isNotFound())
                .andExpect(jsonPath("$.code").value("NOT_FOUND"));
        assertThat(eventsByType("cart.updated")).hasSize(5);
    }

    @Test
    void promotionSelectionUsesBestDiscountAndDocumentedTieBreaks() throws Exception {
        Merchant merchant = saveMerchant("促销商家");
        Customer customer = saveCustomer(merchant);
        Product product = saveProduct(merchant, "促销商品", null);
        ProductVariant variant = saveVariant(product, "SKU-PROMO", 10000, 20, 1, VariantStatus.ACTIVE);
        Instant now = Instant.now();
        UUID highId = UUID.fromString("00000000-0000-4000-8000-000000000002");
        UUID lowId = UUID.fromString("00000000-0000-4000-8000-000000000001");
        savePromotion(merchant, UUID.randomUUID(), "较晚结束的并列", MarketingItemStatus.ACTIVE,
                now.minus(1, ChronoUnit.DAYS), now.plus(2, ChronoUnit.DAYS),
                Map.of("type", "FIXED_AMOUNT_OFF", "amountOffMinor", 1500));
        savePromotion(merchant, highId, "并列高 ID", MarketingItemStatus.ACTIVE,
                now.minus(1, ChronoUnit.DAYS), now.plus(1, ChronoUnit.DAYS),
                Map.of("type", "FIXED_AMOUNT_OFF", "amountOffMinor", 1500));
        savePromotion(merchant, lowId, "并列低 ID", MarketingItemStatus.ACTIVE,
                now.minus(1, ChronoUnit.DAYS), now.plus(1, ChronoUnit.DAYS),
                Map.of("type", "FIXED_AMOUNT_OFF", "amountOffMinor", 1500));
        savePromotion(merchant, UUID.randomUUID(), "百分比促销", MarketingItemStatus.ACTIVE,
                now.minus(1, ChronoUnit.DAYS), now.plus(3, ChronoUnit.DAYS),
                Map.of("type", "PERCENT_OFF", "percentOff", 20, "maxDiscountMinor", 1200));
        savePromotion(merchant, UUID.randomUUID(), "已过期", MarketingItemStatus.ACTIVE,
                now.minus(2, ChronoUnit.DAYS), now.minus(1, ChronoUnit.HOURS),
                Map.of("type", "FIXED_AMOUNT_OFF", "amountOffMinor", 9000));
        savePromotion(merchant, UUID.randomUUID(), "草稿", MarketingItemStatus.DRAFT,
                now.minus(1, ChronoUnit.DAYS), now.plus(3, ChronoUnit.DAYS),
                Map.of("type", "FIXED_AMOUNT_OFF", "amountOffMinor", 9000));
        savePromotion(merchant, UUID.randomUUID(), "未开始", MarketingItemStatus.ACTIVE,
                now.plus(1, ChronoUnit.DAYS), now.plus(3, ChronoUnit.DAYS),
                Map.of("type", "FIXED_AMOUNT_OFF", "amountOffMinor", 9000));
        savePromotion(merchant, UUID.randomUUID(), "满 200 减 90", MarketingItemStatus.ACTIVE,
                now.minus(1, ChronoUnit.DAYS), now.plus(4, ChronoUnit.DAYS),
                Map.of("type", "FIXED_AMOUNT_OFF", "amountOffMinor", 9000,
                        "minSubtotalMinor", 20000));
        String customerId = customer.getId().toString();

        MvcResult firstAdd = addToCartWithFakePrice(customer.getId(), variant.getId(), 1);
        assertThat(firstAdd.getResponse().getStatus()).isEqualTo(200);
        mockMvc.perform(get("/api/v1/cart").header(CUSTOMER_HEADER, customerId))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.subtotalMinor").value(10000))
                .andExpect(jsonPath("$.discountMinor").value(1500))
                .andExpect(jsonPath("$.totalMinor").value(8500))
                .andExpect(jsonPath("$.promotion.promotionId").value(lowId.toString()))
                .andExpect(jsonPath("$.promotion.name").value("并列低 ID"))
                .andExpect(jsonPath("$.promotion.type").value("FIXED_AMOUNT_OFF"))
                .andExpect(jsonPath("$.promotion.discountMinor").value(1500));
        String itemId = JsonPath.read(responseBody(firstAdd), "$.items[0].id");

        addToCartWithFakePrice(customer.getId(), variant.getId(), 1);
        mockMvc.perform(get("/api/v1/cart").header(CUSTOMER_HEADER, customerId))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.subtotalMinor").value(20000))
                .andExpect(jsonPath("$.discountMinor").value(9000))
                .andExpect(jsonPath("$.totalMinor").value(11000))
                .andExpect(jsonPath("$.promotion.name").value("满 200 减 90"))
                .andExpect(jsonPath("$.promotion.discountMinor").value(9000));

        mockMvc.perform(patch("/api/v1/cart/items/{itemId}", itemId)
                        .header(CUSTOMER_HEADER, customerId)
                        .contentType(MediaType.APPLICATION_JSON)
                        .content("""
                                {"quantity":1}
                                """))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.subtotalMinor").value(10000))
                .andExpect(jsonPath("$.discountMinor").value(1500))
                .andExpect(jsonPath("$.totalMinor").value(8500))
                .andExpect(jsonPath("$.promotion.promotionId").value(lowId.toString()));
        List<OutboxEvent> events = eventsByType("cart.updated");
        OutboxEvent latest = events.get(events.size() - 1);
        assertThat(latest.getPayload().keySet()).containsExactlyInAnyOrder(
                "customerId", "merchantId", "itemCount", "totalQuantity", "subtotalMinor",
                "currency", "reason", "updatedAt");
    }

    @Test
    void checkoutHandoffOnlyReturnsFrontendUrlAndHasNoSideEffects() throws Exception {
        Merchant merchant = saveMerchant("结账商家");
        Customer customer = saveCustomer(merchant);
        Product product = saveProduct(merchant, "结账商品", null);
        ProductVariant variant = saveVariant(product, "SKU-CHECKOUT", 5000, 4, 1, VariantStatus.ACTIVE);
        addToCartWithFakePrice(customer.getId(), variant.getId(), 1);
        int eventsBefore = outboxEventRepository.findAll().size();
        long ordersBefore = orderRepository.count();

        mockMvc.perform(post("/api/v1/cart/checkout-handoff")
                        .header(CUSTOMER_HEADER, customer.getId().toString()))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.checkoutUrl").value("http://frontend.test/checkout"));

        assertThat(orderRepository.count()).isEqualTo(ordersBefore);
        assertThat(variantRepository.findById(variant.getId()).orElseThrow().getAvailableQty()).isEqualTo(4);
        assertThat(cartItemRepository.findByCustomerIdOrderByCreatedAtAscIdAsc(customer.getId())).hasSize(1);
        assertThat(outboxEventRepository.findAll()).hasSize(eventsBefore);
    }

    @Test
    void orderUsesServerPricesPromotionSnapshotsStockAndIsIdempotent() throws Exception {
        Merchant merchant = saveMerchant("订单商家");
        Customer customer = saveCustomer(merchant);
        Product product = saveProduct(merchant, "订单商品", "products/order-test.webp");
        ProductVariant first = saveVariant(product, "SKU-ORDER-1", 20000, 5, 3, VariantStatus.ACTIVE);
        ProductVariant second = saveVariant(product, "SKU-ORDER-2", 10000, 10, 1, VariantStatus.ACTIVE);
        savePromotion(merchant, UUID.randomUUID(), "满 300 减 30", MarketingItemStatus.ACTIVE,
                Instant.now().minus(1, ChronoUnit.DAYS), Instant.now().plus(2, ChronoUnit.DAYS),
                Map.of("type", "FIXED_AMOUNT_OFF", "amountOffMinor", 3000,
                        "minSubtotalMinor", 30000));
        addToCartWithFakePrice(customer.getId(), first.getId(), 2);
        addToCartWithFakePrice(customer.getId(), second.getId(), 1);
        String customerId = customer.getId().toString();

        MvcResult created = postOrder(customer.getId(), "order-key-1");
        assertThat(created.getResponse().getStatus()).isEqualTo(201);
        String body = responseBody(created);
        String orderId = JsonPath.read(body, "$.id");
        assertThat(JsonPath.<String>read(body, "$.status")).isEqualTo("CONFIRMED");
        assertThat(JsonPath.<String>read(body, "$.currency")).isEqualTo("CNY");
        assertThat(((Number) JsonPath.read(body, "$.subtotalMinor")).longValue()).isEqualTo(50000);
        assertThat(((Number) JsonPath.read(body, "$.discountMinor")).longValue()).isEqualTo(3000);
        assertThat(((Number) JsonPath.read(body, "$.totalMinor")).longValue()).isEqualTo(47000);
        assertThat(JsonPath.<String>read(body, "$.createdAt")).isNotBlank();
        assertThat(JsonPath.<String>read(body, "$.confirmedAt")).isNotBlank();
        List<Map<String, Object>> responseItems = JsonPath.read(body, "$.items");
        assertThat(responseItems).hasSize(2);
        Map<String, Object> firstResponseItem = responseItems.stream()
                .filter(item -> first.getId().toString().equals(String.valueOf(item.get("variantId"))))
                .findFirst().orElseThrow();
        assertThat(firstResponseItem)
                .containsEntry("sku", "SKU-ORDER-1")
                .containsEntry("productTitle", "订单商品")
                .containsEntry("variantTitle", "规格 SKU-ORDER-1")
                .containsEntry("imageUrl", "/media/products/order-test.webp")
                .containsEntry("currency", "CNY");
        assertThat(((Number) firstResponseItem.get("unitPriceMinor")).longValue()).isEqualTo(20000);
        assertThat(((Number) firstResponseItem.get("quantity")).intValue()).isEqualTo(2);
        assertThat(((Number) firstResponseItem.get("lineTotalMinor")).longValue()).isEqualTo(40000);

        assertThat(variantRepository.findById(first.getId()).orElseThrow().getAvailableQty()).isEqualTo(3);
        assertThat(variantRepository.findById(second.getId()).orElseThrow().getAvailableQty()).isEqualTo(9);
        assertThat(cartItemRepository.findByCustomerIdOrderByCreatedAtAscIdAsc(customer.getId())).isEmpty();
        mockMvc.perform(get("/api/v1/cart").header(CUSTOMER_HEADER, customerId))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.items.length()").value(0));

        Order stored = orderRepository.findById(UUID.fromString(orderId)).orElseThrow();
        assertThat(stored.getStatus().name()).isEqualTo("CONFIRMED");
        assertThat(stored.getConfirmedAt()).isNotNull();
        Map<String, Object> storedFirstItem = stored.getItems().stream()
                .filter(item -> first.getId().toString().equals(String.valueOf(item.get("variantId"))))
                .findFirst().orElseThrow();
        assertThat(storedFirstItem).containsEntry("imageKey", "products/order-test.webp")
                .containsEntry("sku", "SKU-ORDER-1")
                .containsEntry("productTitle", "订单商品")
                .containsEntry("variantTitle", "规格 SKU-ORDER-1")
                .containsEntry("currency", "CNY");
        assertThat(((Number) storedFirstItem.get("unitPriceMinor")).longValue()).isEqualTo(20000);
        assertThat(((Number) storedFirstItem.get("lineTotalMinor")).longValue()).isEqualTo(40000);

        List<OutboxEvent> orderEvents = eventsByType("order.placed");
        assertThat(orderEvents).hasSize(1);
        OutboxEvent placed = orderEvents.get(0);
        assertThat(placed.getPayload().keySet()).containsExactlyInAnyOrder(
                "orderId", "customerId", "merchantId", "totalMinor", "currency", "occurredAt");
        assertThat(payloadText(placed, "orderId")).isEqualTo(orderId);
        assertThat(payloadText(placed, "customerId")).isEqualTo(customerId);
        assertThat(payloadText(placed, "merchantId")).isEqualTo(merchant.getId().toString());
        assertThat(payloadNumber(placed, "totalMinor")).isEqualTo(47000);
        assertThat(payloadText(placed, "currency")).isEqualTo("CNY");

        List<OutboxEvent> inventoryEvents = eventsByType("inventory.level.changed");
        assertThat(inventoryEvents).hasSize(1);
        OutboxEvent inventory = inventoryEvents.get(0);
        assertThat(inventory.getPayload().keySet()).containsExactlyInAnyOrder(
                "variantId", "merchantId", "availableQty", "previousQty", "safetyStock",
                "reason", "occurredAt");
        assertThat(payloadText(inventory, "variantId")).isEqualTo(first.getId().toString());
        assertThat(payloadNumber(inventory, "availableQty")).isEqualTo(3);
        assertThat(payloadNumber(inventory, "previousQty")).isEqualTo(5);
        assertThat(payloadNumber(inventory, "safetyStock")).isEqualTo(3);
        assertThat(payloadText(inventory, "reason")).isEqualTo("ORDER_DEDUCTION");
        assertThat(inventory.getCustomerId()).isNull();

        List<OutboxEvent> clearedCartEvents = eventsByReason("cart.updated", "ORDER_PLACED");
        assertThat(clearedCartEvents).hasSize(1);
        OutboxEvent cleared = clearedCartEvents.get(0);
        assertThat(cleared.getPayload().keySet()).containsExactlyInAnyOrder(
                "customerId", "merchantId", "itemCount", "totalQuantity", "subtotalMinor",
                "currency", "reason", "updatedAt");
        assertThat(payloadNumber(cleared, "itemCount")).isZero();
        assertThat(payloadNumber(cleared, "totalQuantity")).isZero();
        assertThat(payloadNumber(cleared, "subtotalMinor")).isZero();
        assertThat(payloadText(cleared, "currency")).isEqualTo("CNY");
        assertThat(payloadText(cleared, "reason")).isEqualTo("ORDER_PLACED");

        int eventCountBeforeReplay = outboxEventRepository.findAll().size();
        MvcResult replay = postOrder(customer.getId(), "order-key-1");
        assertThat(replay.getResponse().getStatus()).isEqualTo(200);
        assertThat(JsonPath.<String>read(responseBody(replay), "$.id")).isEqualTo(orderId);
        assertThat(orderRepository.count()).isEqualTo(1);
        assertThat(variantRepository.findById(first.getId()).orElseThrow().getAvailableQty()).isEqualTo(3);
        assertThat(outboxEventRepository.findAll()).hasSize(eventCountBeforeReplay);

        Customer other = saveCustomer(merchant);
        MvcResult conflict = postOrder(other.getId(), "order-key-1");
        assertThat(conflict.getResponse().getStatus()).isEqualTo(409);
        assertThat(JsonPath.<String>read(responseBody(conflict), "$.code"))
                .isEqualTo("IDEMPOTENCY_CONFLICT");
        MvcResult emptyCart = postOrder(customer.getId(), "order-key-empty");
        assertThat(emptyCart.getResponse().getStatus()).isEqualTo(409);
        assertThat(JsonPath.<String>read(responseBody(emptyCart), "$.code")).isEqualTo("CONFLICT");
        MvcResult missingKey = postOrder(customer.getId(), null);
        assertThat(missingKey.getResponse().getStatus()).isEqualTo(400);
        assertThat(JsonPath.<String>read(responseBody(missingKey), "$.code")).isEqualTo("VALIDATION_FAILED");

        mockMvc.perform(get("/api/v1/orders").header(CUSTOMER_HEADER, customerId))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.items.length()").value(1))
                .andExpect(jsonPath("$.items[0].id").value(orderId))
                .andExpect(jsonPath("$.nextCursor").value(nullValue()));
        mockMvc.perform(get("/api/v1/orders/{orderId}", orderId).header(CUSTOMER_HEADER, customerId))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.id").value(orderId));
        mockMvc.perform(get("/api/v1/orders/{orderId}", orderId)
                        .header(CUSTOMER_HEADER, other.getId().toString()))
                .andExpect(status().isNotFound())
                .andExpect(jsonPath("$.code").value("NOT_FOUND"));
    }

    @Test
    void failedOrderStorageRollsBackStockCartAndOutboxAndKeepsKeyReusable() throws Exception {
        Merchant merchant = saveMerchant("回滚商家");
        Customer customer = saveCustomer(merchant);
        Product product = saveProduct(merchant, "回滚商品", null);
        ProductVariant variant = saveVariant(product, "SKU-ROLLBACK", 5000, 5, 1, VariantStatus.ACTIVE);
        addToCartWithFakePrice(customer.getId(), variant.getId(), 2);
        int eventsBefore = outboxEventRepository.findAll().size();

        jdbcTemplate.execute("""
                CREATE OR REPLACE FUNCTION reject_order_insert() RETURNS trigger
                LANGUAGE plpgsql AS $$
                BEGIN
                    RAISE EXCEPTION 'forced order failure';
                END
                $$""");
        jdbcTemplate.execute("""
                CREATE TRIGGER reject_order_insert_trigger
                BEFORE INSERT ON orders
                FOR EACH ROW EXECUTE FUNCTION reject_order_insert()
                """);
        try {
            MvcResult failed = postOrder(customer.getId(), "rollback-key");
            assertThat(failed.getResponse().getStatus()).isEqualTo(500);
            assertThat(JsonPath.<String>read(responseBody(failed), "$.code")).isEqualTo("INTERNAL_ERROR");
        } finally {
            jdbcTemplate.execute("DROP TRIGGER IF EXISTS reject_order_insert_trigger ON orders");
            jdbcTemplate.execute("DROP FUNCTION IF EXISTS reject_order_insert()");
        }

        assertThat(orderRepository.count()).isZero();
        assertThat(variantRepository.findById(variant.getId()).orElseThrow().getAvailableQty()).isEqualTo(5);
        assertThat(cartItemRepository.findByCustomerIdOrderByCreatedAtAscIdAsc(customer.getId()))
                .extracting("quantity").containsExactly(2);
        assertThat(outboxEventRepository.findAll()).hasSize(eventsBefore);

        MvcResult retried = postOrder(customer.getId(), "rollback-key");
        assertThat(retried.getResponse().getStatus()).isEqualTo(201);
        assertThat(orderRepository.count()).isEqualTo(1);
        assertThat(variantRepository.findById(variant.getId()).orElseThrow().getAvailableQty()).isEqualTo(3);
        assertThat(cartItemRepository.findByCustomerIdOrderByCreatedAtAscIdAsc(customer.getId())).isEmpty();
    }

    @Test
    void orderListPaginatesByCreationTimeAndIdWithoutDuplicates() throws Exception {
        Merchant merchant = saveMerchant("分页商家");
        Customer customer = saveCustomer(merchant);
        Product product = saveProduct(merchant, "分页商品", null);
        ProductVariant variant = saveVariant(product, "SKU-PAGE", 3000, 10, 1, VariantStatus.ACTIVE);

        addToCartWithFakePrice(customer.getId(), variant.getId(), 1);
        MvcResult firstOrder = postOrder(customer.getId(), "page-order-key-1");
        assertThat(firstOrder.getResponse().getStatus()).isEqualTo(201);
        String firstOrderId = JsonPath.read(responseBody(firstOrder), "$.id");
        addToCartWithFakePrice(customer.getId(), variant.getId(), 1);
        MvcResult secondOrder = postOrder(customer.getId(), "page-order-key-2");
        assertThat(secondOrder.getResponse().getStatus()).isEqualTo(201);
        String secondOrderId = JsonPath.read(responseBody(secondOrder), "$.id");

        MvcResult firstPage = mockMvc.perform(get("/api/v1/orders")
                        .header(CUSTOMER_HEADER, customer.getId().toString())
                        .param("limit", "1"))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.items.length()").value(1))
                .andReturn();
        String firstPageId = JsonPath.read(responseBody(firstPage), "$.items[0].id");
        String cursor = JsonPath.read(responseBody(firstPage), "$.nextCursor");
        assertThat(cursor).isNotBlank();

        MvcResult secondPage = mockMvc.perform(get("/api/v1/orders")
                        .header(CUSTOMER_HEADER, customer.getId().toString())
                        .param("limit", "1")
                        .param("cursor", cursor))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.items.length()").value(1))
                .andExpect(jsonPath("$.nextCursor").value(nullValue()))
                .andReturn();
        String secondPageId = JsonPath.read(responseBody(secondPage), "$.items[0].id");
        assertThat(firstPageId).isNotEqualTo(secondPageId);
        assertThat(List.of(firstPageId, secondPageId))
                .containsExactlyInAnyOrder(firstOrderId, secondOrderId);
    }

    @Test
    void concurrentOrdersForTheLastUnitHaveOneWinner() throws Exception {
        Merchant merchant = saveMerchant("并发商家");
        Customer firstCustomer = saveCustomer(merchant);
        Customer secondCustomer = saveCustomer(merchant);
        Product product = saveProduct(merchant, "最后一件", null);
        ProductVariant variant = saveVariant(product, "SKU-LAST", 5000, 1, 0, VariantStatus.ACTIVE);
        addToCartWithFakePrice(firstCustomer.getId(), variant.getId(), 1);
        addToCartWithFakePrice(secondCustomer.getId(), variant.getId(), 1);

        CountDownLatch ready = new CountDownLatch(2);
        CountDownLatch start = new CountDownLatch(1);
        ExecutorService executor = Executors.newFixedThreadPool(2);
        try {
            Future<MvcResult> firstFuture = executor.submit(() -> {
                ready.countDown();
                start.await(5, TimeUnit.SECONDS);
                return postOrder(firstCustomer.getId(), "concurrent-key-1");
            });
            Future<MvcResult> secondFuture = executor.submit(() -> {
                ready.countDown();
                start.await(5, TimeUnit.SECONDS);
                return postOrder(secondCustomer.getId(), "concurrent-key-2");
            });
            assertThat(ready.await(5, TimeUnit.SECONDS)).isTrue();
            start.countDown();
            MvcResult firstResult = firstFuture.get(30, TimeUnit.SECONDS);
            MvcResult secondResult = secondFuture.get(30, TimeUnit.SECONDS);

            int firstStatus = firstResult.getResponse().getStatus();
            int secondStatus = secondResult.getResponse().getStatus();
            assertThat(List.of(firstStatus, secondStatus)).containsExactlyInAnyOrder(201, 409);
            Customer winner = firstStatus == 201 ? firstCustomer : secondCustomer;
            Customer loser = firstStatus == 201 ? secondCustomer : firstCustomer;
            MvcResult loserResult = firstStatus == 201 ? secondResult : firstResult;
            assertThat(JsonPath.<String>read(responseBody(loserResult), "$.code")).isEqualTo("CONFLICT");

            assertThat(orderRepository.count()).isEqualTo(1);
            assertThat(orderRepository.findAll().get(0).getCustomerId()).isEqualTo(winner.getId());
            assertThat(variantRepository.findById(variant.getId()).orElseThrow().getAvailableQty()).isZero();
            assertThat(cartItemRepository.findByCustomerIdOrderByCreatedAtAscIdAsc(winner.getId())).isEmpty();
            assertThat(cartItemRepository.findByCustomerIdOrderByCreatedAtAscIdAsc(loser.getId())).hasSize(1);
        } finally {
            executor.shutdownNow();
        }
    }

    @Test
    void internalCartAndOrderEndpointsRequireTokenAndMatchingCustomer() throws Exception {
        Merchant merchant = saveMerchant("内部商家");
        Customer customer = saveCustomer(merchant);
        Customer other = saveCustomer(merchant);
        Product product = saveProduct(merchant, "内部商品", null);
        ProductVariant variant = saveVariant(product, "SKU-INTERNAL", 6000, 5, 1, VariantStatus.ACTIVE);
        String customerId = customer.getId().toString();

        mockMvc.perform(get("/internal/v1/customers/{customerId}/cart", customerId)
                        .header(INTERNAL_TOKEN_HEADER, BACKEND_TOKEN)
                        .header(CUSTOMER_HEADER, customerId))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.items.length()").value(0));
        mockMvc.perform(get("/internal/v1/customers/{customerId}/cart", customerId)
                        .header(INTERNAL_TOKEN_HEADER, BACKEND_TOKEN)
                        .header(CUSTOMER_HEADER, UUID.randomUUID().toString()))
                .andExpect(status().isUnauthorized());
        mockMvc.perform(get("/internal/v1/customers/{customerId}/cart", customerId)
                        .header(INTERNAL_TOKEN_HEADER, BACKEND_TOKEN)
                        .header(CUSTOMER_HEADER, other.getId().toString()))
                .andExpect(status().isForbidden());
        mockMvc.perform(get("/internal/v1/customers/{customerId}/cart", customerId)
                        .header(INTERNAL_TOKEN_HEADER, BACKEND_TOKEN)
                        .header(MERCHANT_HEADER, merchant.getId().toString()))
                .andExpect(status().isForbidden());
        mockMvc.perform(get("/internal/v1/customers/{customerId}/cart", customerId)
                        .header(CUSTOMER_HEADER, customerId))
                .andExpect(status().isUnauthorized());

        mockMvc.perform(post("/internal/v1/customers/{customerId}/cart/items", customerId)
                        .header(INTERNAL_TOKEN_HEADER, BACKEND_TOKEN)
                        .header(CUSTOMER_HEADER, customerId)
                        .contentType(MediaType.APPLICATION_JSON)
                        .content("""
                                {"variantId":"%s","quantity":1}
                                """.formatted(variant.getId())))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.items.length()").value(1));
        mockMvc.perform(post("/internal/v1/customers/{customerId}/cart/checkout-handoff", customerId)
                        .header(INTERNAL_TOKEN_HEADER, BACKEND_TOKEN)
                        .header(CUSTOMER_HEADER, customerId))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.checkoutUrl").value("http://frontend.test/checkout"));

        MvcResult created = mockMvc.perform(post("/internal/v1/customers/{customerId}/orders", customerId)
                        .header(INTERNAL_TOKEN_HEADER, BACKEND_TOKEN)
                        .header(CUSTOMER_HEADER, customerId)
                        .header(IDEMPOTENCY_KEY_HEADER, "internal-order-key"))
                .andExpect(status().isCreated())
                .andReturn();
        String orderId = JsonPath.read(responseBody(created), "$.id");
        assertThat(cartItemRepository.findByCustomerIdOrderByCreatedAtAscIdAsc(customer.getId())).isEmpty();

        mockMvc.perform(get("/internal/v1/customers/{customerId}/orders", customerId)
                        .header(INTERNAL_TOKEN_HEADER, BACKEND_TOKEN)
                        .header(CUSTOMER_HEADER, customerId))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.items.length()").value(1))
                .andExpect(jsonPath("$.items[0].id").value(orderId));
        mockMvc.perform(get("/internal/v1/orders/{orderId}", orderId)
                        .header(INTERNAL_TOKEN_HEADER, BACKEND_TOKEN)
                        .header(CUSTOMER_HEADER, customerId))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.id").value(orderId));
        mockMvc.perform(get("/internal/v1/orders/{orderId}", orderId)
                        .header(INTERNAL_TOKEN_HEADER, BACKEND_TOKEN)
                        .header(CUSTOMER_HEADER, other.getId().toString()))
                .andExpect(status().isNotFound())
                .andExpect(jsonPath("$.code").value("NOT_FOUND"));
        mockMvc.perform(get("/internal/v1/orders/{orderId}", orderId)
                        .header(INTERNAL_TOKEN_HEADER, BACKEND_TOKEN)
                        .header(MERCHANT_HEADER, merchant.getId().toString()))
                .andExpect(status().isForbidden())
                .andExpect(jsonPath("$.code").value("FORBIDDEN"));
    }

    @Test
    void cartValidatesSaleabilityOwnershipQuantityAndActorRole() throws Exception {
        Merchant firstMerchant = saveMerchant("校验商家 A");
        Merchant secondMerchant = saveMerchant("校验商家 B");
        Customer firstCustomer = saveCustomer(firstMerchant);
        Customer secondCustomer = saveCustomer(firstMerchant);
        Product firstProduct = saveProduct(firstMerchant, "可售商品", null);
        Product otherProduct = saveProduct(secondMerchant, "其他商家商品", null);
        ProductVariant sellable = saveVariant(firstProduct, "SKU-SELLABLE", 1000, 2, 0, VariantStatus.ACTIVE);
        ProductVariant inactive = saveVariant(firstProduct, "SKU-INACTIVE", 1000, 5, 0, VariantStatus.INACTIVE);
        ProductVariant foreign = saveVariant(otherProduct, "SKU-FOREIGN", 1000, 5, 0, VariantStatus.ACTIVE);
        String customerId = firstCustomer.getId().toString();

        MvcResult added = addToCartWithFakePrice(firstCustomer.getId(), sellable.getId(), 1);
        assertThat(added.getResponse().getStatus()).isEqualTo(200);
        String itemId = JsonPath.read(responseBody(added), "$.items[0].id");
        mockMvc.perform(post("/api/v1/cart/items")
                        .header(CUSTOMER_HEADER, customerId)
                        .contentType(MediaType.APPLICATION_JSON)
                        .content("""
                                {"variantId":"%s","quantity":1}
                                """.formatted(foreign.getId())))
                .andExpect(status().isNotFound())
                .andExpect(jsonPath("$.code").value("NOT_FOUND"));
        mockMvc.perform(post("/api/v1/cart/items")
                        .header(CUSTOMER_HEADER, customerId)
                        .contentType(MediaType.APPLICATION_JSON)
                        .content("""
                                {"variantId":"%s","quantity":2}
                                """.formatted(sellable.getId())))
                .andExpect(status().isConflict())
                .andExpect(jsonPath("$.code").value("CONFLICT"));
        mockMvc.perform(post("/api/v1/cart/items")
                        .header(CUSTOMER_HEADER, customerId)
                        .contentType(MediaType.APPLICATION_JSON)
                        .content("""
                                {"variantId":"%s","quantity":0}
                                """.formatted(sellable.getId())))
                .andExpect(status().isBadRequest())
                .andExpect(jsonPath("$.code").value("VALIDATION_FAILED"));
        mockMvc.perform(post("/api/v1/cart/items")
                        .header(CUSTOMER_HEADER, customerId)
                        .contentType(MediaType.APPLICATION_JSON)
                        .content("""
                                {"variantId":"%s","quantity":1}
                                """.formatted(inactive.getId())))
                .andExpect(status().isConflict())
                .andExpect(jsonPath("$.code").value("CONFLICT"));
        mockMvc.perform(patch("/api/v1/cart/items/{itemId}", itemId)
                        .header(CUSTOMER_HEADER, customerId)
                        .contentType(MediaType.APPLICATION_JSON)
                        .content("""
                                {"quantity":3}
                                """))
                .andExpect(status().isConflict())
                .andExpect(jsonPath("$.code").value("CONFLICT"));
        assertThat(cartItemRepository.findByCustomerIdAndVariantId(
                firstCustomer.getId(), sellable.getId()).orElseThrow().getQuantity()).isEqualTo(1);

        MvcResult secondAdded = addToCartWithFakePrice(secondCustomer.getId(), sellable.getId(), 1);
        String secondItemId = JsonPath.read(responseBody(secondAdded), "$.items[0].id");
        mockMvc.perform(patch("/api/v1/cart/items/{itemId}", secondItemId)
                        .header(CUSTOMER_HEADER, customerId)
                        .contentType(MediaType.APPLICATION_JSON)
                        .content("""
                                {"quantity":1}
                                """))
                .andExpect(status().isNotFound());
        mockMvc.perform(delete("/api/v1/cart/items/{itemId}", secondItemId)
                        .header(CUSTOMER_HEADER, customerId))
                .andExpect(status().isNotFound());
        mockMvc.perform(get("/api/v1/cart"))
                .andExpect(status().isUnauthorized())
                .andExpect(jsonPath("$.code").value("UNAUTHENTICATED"));
        mockMvc.perform(get("/api/v1/cart").header(MERCHANT_HEADER, firstMerchant.getId().toString()))
                .andExpect(status().isForbidden())
                .andExpect(jsonPath("$.code").value("FORBIDDEN"));
    }

    private Merchant saveMerchant(String name) {
        return merchantRepository.save(new Merchant(UUID.randomUUID(), name, "Asia/Shanghai", "CNY"));
    }

    private Customer saveCustomer(Merchant merchant) {
        return customerRepository.save(new Customer(UUID.randomUUID(), merchant, "测试客户"));
    }

    private Product saveProduct(Merchant merchant, String title, String imageKey) {
        List<Map<String, Object>> images = imageKey == null
                ? List.of()
                : List.of(Map.of("key", imageKey, "alt", "测试图", "width", 100, "height", 80));
        return productRepository.save(new Product(
                UUID.randomUUID(), merchant, title, "测试分类", "测试描述", images, Map.of(), ProductStatus.ACTIVE));
    }

    private ProductVariant saveVariant(Product product, String sku, long priceMinor, int availableQty,
            int safetyStock, VariantStatus status) {
        return variantRepository.save(new ProductVariant(
                UUID.randomUUID(), product, sku, "规格 " + sku, Map.of("颜色", "标准"),
                priceMinor, "CNY", availableQty, safetyStock, status));
    }

    private void savePromotion(Merchant merchant, UUID id, String name, MarketingItemStatus status,
            Instant startsAt, Instant endsAt, Map<String, Object> rule) {
        marketingItemRepository.save(new MarketingItem(
                id, merchant.getId(), MarketingItemKind.PROMOTION, name, status,
                startsAt, endsAt, rule, Map.of("title", name)));
    }

    private MvcResult addToCartWithFakePrice(UUID customerId, UUID variantId, int quantity) throws Exception {
        return mockMvc.perform(post("/api/v1/cart/items")
                        .header(CUSTOMER_HEADER, customerId.toString())
                        .contentType(MediaType.APPLICATION_JSON)
                        .content("""
                                {"variantId":"%s","quantity":%d,"priceMinor":1,"unitPriceMinor":1}
                                """.formatted(variantId, quantity)))
                .andReturn();
    }

    private MvcResult postOrder(UUID customerId, String idempotencyKey) throws Exception {
        MockHttpServletRequestBuilder request = post("/api/v1/orders")
                .header(CUSTOMER_HEADER, customerId.toString());
        if (idempotencyKey != null) {
            request.header(IDEMPOTENCY_KEY_HEADER, idempotencyKey);
        }
        return mockMvc.perform(request).andReturn();
    }

    private List<OutboxEvent> eventsByType(String eventType) {
        return outboxEventRepository.findAll().stream()
                .filter(event -> eventType.equals(event.getEventType()))
                .toList();
    }

    private List<OutboxEvent> eventsByReason(String eventType, String reason) {
        return eventsByType(eventType).stream()
                .filter(event -> reason.equals(String.valueOf(event.getPayload().get("reason"))))
                .toList();
    }

    private static String payloadText(OutboxEvent event, String key) {
        return String.valueOf(event.getPayload().get(key));
    }

    private static long payloadNumber(OutboxEvent event, String key) {
        return ((Number) event.getPayload().get(key)).longValue();
    }

    private static String responseBody(MvcResult result) throws Exception {
        return result.getResponse().getContentAsString(StandardCharsets.UTF_8);
    }

    private static String jdbcUrlWithSchema() {
        String separator = BASE_URL.contains("?") ? "&" : "?";
        return BASE_URL + separator + "currentSchema=" + SCHEMA;
    }

    private static String databaseName(String jdbcUrl) {
        String withoutQuery = jdbcUrl.contains("?") ? jdbcUrl.substring(0, jdbcUrl.indexOf('?')) : jdbcUrl;
        return withoutQuery.substring(withoutQuery.lastIndexOf('/') + 1);
    }

    private static String requireEnv(String name) {
        String value = System.getenv(name);
        if (value == null || value.isBlank()) {
            throw new ExceptionInInitializerError(
                    "缺少环境变量 " + name + "；请先导出 .env 再运行 ./mvnw verify -Ppostgres-it");
        }
        return value;
    }
}
