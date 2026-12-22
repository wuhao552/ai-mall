package com.proactivecommerce.merchant;

import static org.assertj.core.api.Assertions.assertThat;
import static org.hamcrest.Matchers.nullValue;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

import com.jayway.jsonpath.JsonPath;
import com.proactivecommerce.approval.domain.ChangeTargetType;
import com.proactivecommerce.approval.domain.ChangeType;
import com.proactivecommerce.approval.domain.RequestedByType;
import com.proactivecommerce.approval.domain.StagedChange;
import com.proactivecommerce.approval.domain.StagedChangeStatus;
import com.proactivecommerce.approval.infrastructure.StagedChangeRepository;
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
import com.proactivecommerce.order.domain.OrderStatus;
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
import java.sql.Timestamp;
import java.time.Instant;
import java.time.temporal.ChronoUnit;
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;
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
 * T-09 integration tests: merchant analytics, marketing/policy reads, staged
 * change validation/idempotency, approval execution across all five change
 * types, audit/event emission, expiry/version conflicts, permissions and
 * concurrent approvals.
 */
@SpringBootTest
@AutoConfigureMockMvc
@ActiveProfiles("local")
class MerchantOperationsApprovalIT {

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
        registry.add("spring.datasource.url", MerchantOperationsApprovalIT::jdbcUrlWithSchema);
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
    private OrderRepository orderRepository;

    @Autowired
    private StagedChangeRepository stagedChangeRepository;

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
    void analyticsComputeDeterministicMetricsZeroDefaultsAndScopedReads() throws Exception {
        Instant now = Instant.now();
        Merchant merchant = saveMerchant("分析商家");
        Customer customer = saveCustomer(merchant);
        Product productA = saveProduct(merchant, "分析商品A", ProductStatus.ACTIVE);
        ProductVariant variantA = saveVariant(productA, "SKU-AN-A", 10000L, 2, 2, VariantStatus.ACTIVE);
        Product productB = saveProduct(merchant, "分析商品B", ProductStatus.ACTIVE);
        ProductVariant variantB = saveVariant(productB, "SKU-AN-B", 5000L, 10, 1, VariantStatus.ACTIVE);
        Instant activeStart = now.minus(1, ChronoUnit.HOURS);
        Instant activeEnd = now.plus(1, ChronoUnit.HOURS);
        saveMarketingItem(merchant, MarketingItemKind.PROMOTION, "生效促销",
                MarketingItemStatus.ACTIVE, activeStart, activeEnd,
                Map.of("type", "FIXED_AMOUNT_OFF", "amountOffMinor", 1000), Map.of("title", "促销"));
        saveMarketingItem(merchant, MarketingItemKind.PROMOTION, "过期促销",
                MarketingItemStatus.ACTIVE, now.minus(2, ChronoUnit.HOURS), now.minus(1, ChronoUnit.HOURS),
                Map.of("type", "FIXED_AMOUNT_OFF", "amountOffMinor", 1000), Map.of("title", "过期"));
        saveMarketingItem(merchant, MarketingItemKind.PROMOTION, "草稿促销",
                MarketingItemStatus.DRAFT, activeStart, activeEnd,
                Map.of("type", "FIXED_AMOUNT_OFF", "amountOffMinor", 1000), Map.of("title", "草稿"));
        saveMarketingItem(merchant, MarketingItemKind.CAMPAIGN, "生效活动",
                MarketingItemStatus.ACTIVE, activeStart, activeEnd,
                Map.of(), Map.of("headline", "活动"));
        savePendingChange(merchant, productA, "待审批标题");
        saveOrder(merchant, customer, OrderStatus.CONFIRMED,
                List.of(orderItem(productA, variantA, 2), orderItem(productB, variantB, 1)),
                now.minus(10, ChronoUnit.MINUTES));
        saveOrder(merchant, customer, OrderStatus.CONFIRMED,
                List.of(orderItem(productA, variantA, 1)),
                now.minus(5, ChronoUnit.MINUTES));
        saveOrder(merchant, customer, OrderStatus.CANCELLED,
                List.of(orderItem(productA, variantA, 10)),
                now.minus(4, ChronoUnit.MINUTES));
        saveOrder(merchant, customer, OrderStatus.CONFIRMED,
                List.of(orderItem(productB, variantB, 3)),
                now.minus(2, ChronoUnit.DAYS));

        String from = now.minus(1, ChronoUnit.HOURS).toString();
        String to = now.plus(1, ChronoUnit.HOURS).toString();
        MvcResult overviewResult = mockMvc.perform(get("/api/v1/merchant/analytics/overview")
                        .header(MERCHANT_HEADER, merchant.getId().toString())
                        .param("from", from)
                        .param("to", to))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.merchantId").value(merchant.getId().toString()))
                .andExpect(jsonPath("$.from").value(from))
                .andExpect(jsonPath("$.to").value(to))
                .andExpect(jsonPath("$.timezone").value("Asia/Shanghai"))
                .andExpect(jsonPath("$.currency").value("CNY"))
                .andExpect(jsonPath("$.metrics.gmvMinor").value(35000))
                .andExpect(jsonPath("$.metrics.orderCount").value(2))
                .andExpect(jsonPath("$.metrics.unitsSold").value(4))
                .andExpect(jsonPath("$.metrics.lowStockVariantCount").value(1))
                .andExpect(jsonPath("$.metrics.pendingChangeCount").value(1))
                .andExpect(jsonPath("$.metrics.activePromotionCount").value(1))
                .andExpect(jsonPath("$.metrics.activeCampaignCount").value(1))
                .andExpect(jsonPath("$.definitions.length()").value(7))
                .andReturn();
        assertThat(JsonPath.<List<String>>read(responseBody(overviewResult), "$.definitions[*].key"))
                .containsExactly("gmvMinor", "orderCount", "unitsSold", "lowStockVariantCount",
                        "pendingChangeCount", "activePromotionCount", "activeCampaignCount");

        mockMvc.perform(get("/api/v1/merchant/analytics/products")
                        .header(MERCHANT_HEADER, merchant.getId().toString())
                        .param("from", from)
                        .param("to", to))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.items.length()").value(2))
                .andExpect(jsonPath("$.items[0].productId").value(productA.getId().toString()))
                .andExpect(jsonPath("$.items[0].productTitle").value("分析商品A"))
                .andExpect(jsonPath("$.items[0].unitsSold").value(3))
                .andExpect(jsonPath("$.items[0].salesMinor").value(30000))
                .andExpect(jsonPath("$.items[0].currency").value("CNY"))
                .andExpect(jsonPath("$.items[1].productId").value(productB.getId().toString()))
                .andExpect(jsonPath("$.items[1].unitsSold").value(1))
                .andExpect(jsonPath("$.items[1].salesMinor").value(5000))
                .andExpect(jsonPath("$.definitions.length()").value(2));

        Merchant emptyMerchant = saveMerchant("空商家");
        mockMvc.perform(get("/api/v1/merchant/analytics/overview")
                        .header(MERCHANT_HEADER, emptyMerchant.getId().toString())
                        .param("from", from)
                        .param("to", to))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.metrics.gmvMinor").value(0))
                .andExpect(jsonPath("$.metrics.orderCount").value(0))
                .andExpect(jsonPath("$.metrics.unitsSold").value(0))
                .andExpect(jsonPath("$.metrics.lowStockVariantCount").value(0))
                .andExpect(jsonPath("$.metrics.pendingChangeCount").value(0))
                .andExpect(jsonPath("$.metrics.activePromotionCount").value(0))
                .andExpect(jsonPath("$.metrics.activeCampaignCount").value(0));
        mockMvc.perform(get("/api/v1/merchant/analytics/products")
                        .header(MERCHANT_HEADER, emptyMerchant.getId().toString())
                        .param("from", from)
                        .param("to", to))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.items.length()").value(0))
                .andExpect(jsonPath("$.definitions.length()").value(2));

        mockMvc.perform(get("/internal/v1/merchants/{merchantId}/analytics/overview", merchant.getId())
                        .header(MERCHANT_HEADER, merchant.getId().toString())
                        .header(INTERNAL_TOKEN_HEADER, BACKEND_TOKEN)
                        .param("from", from)
                        .param("to", to))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.metrics.gmvMinor").value(35000))
                .andExpect(jsonPath("$.metrics.pendingChangeCount").value(1));
        mockMvc.perform(get("/internal/v1/merchants/{merchantId}/analytics/products", merchant.getId())
                        .header(MERCHANT_HEADER, merchant.getId().toString())
                        .header(INTERNAL_TOKEN_HEADER, BACKEND_TOKEN)
                        .param("from", from)
                        .param("to", to))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.items.length()").value(2));

        mockMvc.perform(get("/api/v1/merchant/analytics/overview")
                        .header(CUSTOMER_HEADER, customer.getId().toString())
                        .param("from", from)
                        .param("to", to))
                .andExpect(status().isForbidden())
                .andExpect(jsonPath("$.code").value("FORBIDDEN"));
        mockMvc.perform(get("/api/v1/merchant/analytics/overview")
                        .header(MERCHANT_HEADER, merchant.getId().toString())
                        .param("from", to)
                        .param("to", from))
                .andExpect(status().isBadRequest())
                .andExpect(jsonPath("$.code").value("VALIDATION_FAILED"));
        mockMvc.perform(get("/api/v1/merchant/analytics/overview")
                        .header(MERCHANT_HEADER, merchant.getId().toString())
                        .param("from", "not-a-time")
                        .param("to", to))
                .andExpect(status().isBadRequest())
                .andExpect(jsonPath("$.code").value("VALIDATION_FAILED"));
        mockMvc.perform(get("/api/v1/merchant/analytics/overview")
                        .header(MERCHANT_HEADER, merchant.getId().toString()))
                .andExpect(status().isBadRequest())
                .andExpect(jsonPath("$.code").value("VALIDATION_FAILED"));
        mockMvc.perform(get("/api/v1/merchant/analytics/overview")
                        .param("from", from)
                        .param("to", to))
                .andExpect(status().isUnauthorized())
                .andExpect(jsonPath("$.code").value("UNAUTHENTICATED"));
        mockMvc.perform(get("/internal/v1/merchants/{merchantId}/analytics/overview", merchant.getId())
                        .header(MERCHANT_HEADER, emptyMerchant.getId().toString())
                        .header(INTERNAL_TOKEN_HEADER, BACKEND_TOKEN)
                        .param("from", from)
                        .param("to", to))
                .andExpect(status().isForbidden())
                .andExpect(jsonPath("$.code").value("FORBIDDEN"));
        mockMvc.perform(get("/internal/v1/merchants/{merchantId}/analytics/overview", merchant.getId())
                        .header(MERCHANT_HEADER, merchant.getId().toString())
                        .param("from", from)
                        .param("to", to))
                .andExpect(status().isUnauthorized())
                .andExpect(jsonPath("$.code").value("UNAUTHENTICATED"));
    }

    @Test
    void merchantMarketingPoliciesContextAndStorePoliciesAreScoped() throws Exception {
        List<Map<String, Object>> merchantOnePolicies = List.of(
                Map.of("type", "shipping", "title", "配送政策", "body", "满额包邮"),
                Map.of("type", "returns", "title", "退货政策", "body", "七天无理由"));
        List<Map<String, Object>> merchantTwoPolicies = List.of(
                Map.of("type", "price_match", "title", "价保政策", "body", "七天价保"));
        Merchant merchantOne = saveMerchant("政策商家一", merchantOnePolicies);
        Merchant merchantTwo = saveMerchant("政策商家二", merchantTwoPolicies);
        Customer customerOne = saveCustomer(merchantOne);
        Customer customerTwo = saveCustomer(merchantTwo);
        Instant now = Instant.now();
        MarketingItem promotionOne = saveMarketingItem(merchantOne, MarketingItemKind.PROMOTION, "促销一",
                MarketingItemStatus.ACTIVE, now.minus(1, ChronoUnit.HOURS), now.plus(1, ChronoUnit.HOURS),
                Map.of("type", "FIXED_AMOUNT_OFF", "amountOffMinor", 1000), Map.of("title", "促销一"));
        MarketingItem promotionTwo = saveMarketingItem(merchantOne, MarketingItemKind.PROMOTION, "促销二",
                MarketingItemStatus.DRAFT, now.minus(1, ChronoUnit.HOURS), now.plus(1, ChronoUnit.HOURS),
                Map.of("type", "PERCENT_OFF", "percentOff", 10), Map.of("title", "促销二"));
        saveMarketingItem(merchantOne, MarketingItemKind.CAMPAIGN, "活动一",
                MarketingItemStatus.DRAFT, now.minus(1, ChronoUnit.HOURS), now.plus(1, ChronoUnit.HOURS),
                Map.of(), Map.of("headline", "活动一"));
        saveMarketingItem(merchantTwo, MarketingItemKind.PROMOTION, "其他促销",
                MarketingItemStatus.ACTIVE, now.minus(1, ChronoUnit.HOURS), now.plus(1, ChronoUnit.HOURS),
                Map.of("type", "FIXED_AMOUNT_OFF", "amountOffMinor", 500), Map.of("title", "其他"));

        MvcResult promotionPageOne = mockMvc.perform(get("/api/v1/merchant/promotions")
                        .header(MERCHANT_HEADER, merchantOne.getId().toString())
                        .param("limit", "1"))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.items.length()").value(1))
                .andReturn();
        String firstCursor = JsonPath.<String>read(responseBody(promotionPageOne), "$.nextCursor");
        assertThat(firstCursor).isNotBlank();
        MvcResult promotionPageTwo = mockMvc.perform(get("/api/v1/merchant/promotions")
                        .header(MERCHANT_HEADER, merchantOne.getId().toString())
                        .param("limit", "1")
                        .param("cursor", firstCursor))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.items.length()").value(1))
                .andExpect(jsonPath("$.nextCursor").value(nullValue()))
                .andReturn();
        Set<String> promotionIds = new LinkedHashSet<>();
        promotionIds.add(JsonPath.<String>read(responseBody(promotionPageOne), "$.items[0].id"));
        promotionIds.add(JsonPath.<String>read(responseBody(promotionPageTwo), "$.items[0].id"));
        assertThat(promotionIds).containsExactlyInAnyOrder(
                promotionOne.getId().toString(), promotionTwo.getId().toString());

        mockMvc.perform(get("/api/v1/merchant/campaigns")
                        .header(MERCHANT_HEADER, merchantOne.getId().toString()))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.items.length()").value(1))
                .andExpect(jsonPath("$.items[0].kind").value("CAMPAIGN"))
                .andExpect(jsonPath("$.items[0].name").value("活动一"));
        mockMvc.perform(get("/api/v1/merchant/policies")
                        .header(MERCHANT_HEADER, merchantOne.getId().toString()))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.length()").value(2))
                .andExpect(jsonPath("$[0].type").value("shipping"))
                .andExpect(jsonPath("$[0].title").value("配送政策"))
                .andExpect(jsonPath("$[0].body").value("满额包邮"));

        mockMvc.perform(get("/internal/v1/merchants/{merchantId}/promotions", merchantOne.getId())
                        .header(MERCHANT_HEADER, merchantOne.getId().toString())
                        .header(INTERNAL_TOKEN_HEADER, BACKEND_TOKEN))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.items.length()").value(2));
        mockMvc.perform(get("/internal/v1/merchants/{merchantId}/campaigns", merchantOne.getId())
                        .header(MERCHANT_HEADER, merchantOne.getId().toString())
                        .header(INTERNAL_TOKEN_HEADER, BACKEND_TOKEN))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.items.length()").value(1));
        mockMvc.perform(get("/internal/v1/merchants/{merchantId}/policies", merchantOne.getId())
                        .header(MERCHANT_HEADER, merchantOne.getId().toString())
                        .header(INTERNAL_TOKEN_HEADER, BACKEND_TOKEN))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.length()").value(2));
        mockMvc.perform(get("/internal/v1/merchants/{merchantId}/context", merchantOne.getId())
                        .header(MERCHANT_HEADER, merchantOne.getId().toString())
                        .header(INTERNAL_TOKEN_HEADER, BACKEND_TOKEN))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.merchantId").value(merchantOne.getId().toString()))
                .andExpect(jsonPath("$.name").value("政策商家一"))
                .andExpect(jsonPath("$.timezone").value("Asia/Shanghai"))
                .andExpect(jsonPath("$.currency").value("CNY"))
                .andExpect(jsonPath("$.policies.length()").value(2))
                .andExpect(jsonPath("$.policies[0].type").value("shipping"));

        mockMvc.perform(get("/api/v1/store-policies")
                        .header(CUSTOMER_HEADER, customerOne.getId().toString()))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.length()").value(2))
                .andExpect(jsonPath("$[0].title").value("配送政策"));
        mockMvc.perform(get("/api/v1/store-policies")
                        .header(CUSTOMER_HEADER, customerTwo.getId().toString()))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.length()").value(1))
                .andExpect(jsonPath("$[0].type").value("price_match"));
        mockMvc.perform(get("/internal/v1/store-policies")
                        .header(CUSTOMER_HEADER, customerOne.getId().toString())
                        .header(INTERNAL_TOKEN_HEADER, BACKEND_TOKEN))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.length()").value(2));

        mockMvc.perform(get("/api/v1/merchant/promotions")
                        .header(CUSTOMER_HEADER, customerOne.getId().toString()))
                .andExpect(status().isForbidden())
                .andExpect(jsonPath("$.code").value("FORBIDDEN"));
        mockMvc.perform(get("/api/v1/store-policies")
                        .header(MERCHANT_HEADER, merchantOne.getId().toString()))
                .andExpect(status().isForbidden())
                .andExpect(jsonPath("$.code").value("FORBIDDEN"));
        mockMvc.perform(get("/api/v1/merchant/promotions"))
                .andExpect(status().isUnauthorized())
                .andExpect(jsonPath("$.code").value("UNAUTHENTICATED"));
        mockMvc.perform(get("/internal/v1/merchants/{merchantId}/promotions", merchantOne.getId())
                        .header(MERCHANT_HEADER, merchantOne.getId().toString()))
                .andExpect(status().isUnauthorized())
                .andExpect(jsonPath("$.code").value("UNAUTHENTICATED"));
        mockMvc.perform(get("/internal/v1/merchants/{merchantId}/promotions", merchantOne.getId())
                        .header(MERCHANT_HEADER, merchantTwo.getId().toString())
                        .header(INTERNAL_TOKEN_HEADER, BACKEND_TOKEN))
                .andExpect(status().isForbidden())
                .andExpect(jsonPath("$.code").value("FORBIDDEN"));
        mockMvc.perform(get("/internal/v1/store-policies")
                        .header(CUSTOMER_HEADER, customerOne.getId().toString()))
                .andExpect(status().isUnauthorized())
                .andExpect(jsonPath("$.code").value("UNAUTHENTICATED"));
    }

    @Test
    void stagedChangeCreationValidatesPayloadsTargetsIdempotencyAndListsWithCursor() throws Exception {
        Instant now = Instant.now();
        Merchant merchant = saveMerchant("变更商家");
        Merchant otherMerchant = saveMerchant("另一商家");
        Product product = saveProduct(merchant, "原商品", ProductStatus.ACTIVE);
        ProductVariant variant = saveVariant(product, "SKU-CHG-1", 10000L, 5, 2, VariantStatus.ACTIVE);

        String productPayload = """
                {"title":"新标题","description":"新描述","status":"DRAFT"}
                """;
        String productBody = targetBody("PRODUCT_UPDATE", "PRODUCT", product.getId(),
                product.getVersion(), productPayload);
        MvcResult productCreated = createPublicChange(merchant.getId(), "create-product-key", productBody);
        assertThat(productCreated.getResponse().getStatus()).isEqualTo(201);
        String productCreatedBody = responseBody(productCreated);
        String productChangeId = JsonPath.<String>read(productCreatedBody, "$.id");
        assertThat(JsonPath.<String>read(productCreatedBody, "$.status")).isEqualTo("PENDING");
        assertThat(JsonPath.<String>read(productCreatedBody, "$.requestedByType")).isEqualTo("HUMAN");
        assertThat(JsonPath.<String>read(productCreatedBody, "$.requestedById"))
                .isEqualTo(merchant.getId().toString());
        assertThat(JsonPath.<Integer>read(productCreatedBody, "$.baseVersion"))
                .isEqualTo(product.getVersion());
        assertThat(JsonPath.<String>read(productCreatedBody, "$.currentTarget.title"))
                .isEqualTo("原商品");
        assertThat(JsonPath.<List<String>>read(productCreatedBody, "$.diff[*].field"))
                .contains("title", "description", "status");
        assertThat(JsonPath.<String>read(productCreatedBody, "$.proposedPayload.title"))
                .isEqualTo("新标题");

        MvcResult priceCreated = createPublicChange(merchant.getId(), "create-price-key",
                targetBody("VARIANT_PRICE_UPDATE", "PRODUCT_VARIANT", variant.getId(),
                        variant.getVersion(), """
                                {"priceMinor":1200,"currency":"CNY"}
                                """));
        assertThat(priceCreated.getResponse().getStatus()).isEqualTo(201);
        MvcResult inventoryCreated = createPublicChange(merchant.getId(), "create-inventory-key",
                targetBody("INVENTORY_ADJUST", "PRODUCT_VARIANT", variant.getId(),
                        variant.getVersion(), """
                                {"availableQty":7,"safetyStock":2}
                                """));
        assertThat(inventoryCreated.getResponse().getStatus()).isEqualTo(201);

        String startsAt = now.plus(1, ChronoUnit.HOURS).toString();
        String endsAt = now.plus(2, ChronoUnit.HOURS).toString();
        String promotionPayload = """
                {"name":"新促销","status":"ACTIVE","startsAt":"%s","endsAt":"%s",
                 "rule":{"type":"FIXED_AMOUNT_OFF","amountOffMinor":1000},
                 "content":{"title":"促销文案"}}
                """.formatted(startsAt, endsAt);
        MvcResult promotionCreated = createPublicChange(merchant.getId(), "create-promotion-key",
                targetBody("PROMOTION_UPSERT", "MARKETING_ITEM", null, null, promotionPayload));
        assertThat(promotionCreated.getResponse().getStatus()).isEqualTo(201);
        String promotionCreatedBody = responseBody(promotionCreated);
        assertThat(JsonPath.<Object>read(promotionCreatedBody, "$.currentTarget")).isNull();
        assertThat(JsonPath.<List<String>>read(promotionCreatedBody, "$.diff[*].field"))
                .contains("name", "status", "rule", "content");

        String campaignPayload = """
                {"name":"新活动","status":"DRAFT","content":{"headline":"活动"}}
                """;
        MvcResult campaignCreated = createPublicChange(merchant.getId(), "create-campaign-key",
                targetBody("CAMPAIGN_UPSERT", "MARKETING_ITEM", null, null, campaignPayload));
        assertThat(campaignCreated.getResponse().getStatus()).isEqualTo(201);

        assertThat(stagedChangeRepository.count()).isEqualTo(5);

        MvcResult pageOne = mockMvc.perform(get("/api/v1/merchant/changes")
                        .header(MERCHANT_HEADER, merchant.getId().toString())
                        .param("limit", "2"))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.items.length()").value(2))
                .andReturn();
        String cursorOne = JsonPath.<String>read(responseBody(pageOne), "$.nextCursor");
        assertThat(cursorOne).isNotBlank();
        MvcResult pageTwo = mockMvc.perform(get("/api/v1/merchant/changes")
                        .header(MERCHANT_HEADER, merchant.getId().toString())
                        .param("limit", "2")
                        .param("cursor", cursorOne))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.items.length()").value(2))
                .andReturn();
        String cursorTwo = JsonPath.<String>read(responseBody(pageTwo), "$.nextCursor");
        assertThat(cursorTwo).isNotBlank();
        mockMvc.perform(get("/api/v1/merchant/changes")
                        .header(MERCHANT_HEADER, merchant.getId().toString())
                        .param("limit", "2")
                        .param("cursor", cursorTwo))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.items.length()").value(1))
                .andExpect(jsonPath("$.nextCursor").value(nullValue()));
        mockMvc.perform(get("/api/v1/merchant/changes")
                        .header(MERCHANT_HEADER, merchant.getId().toString())
                        .param("status", "PENDING")
                        .param("limit", "100"))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.items.length()").value(5));
        mockMvc.perform(get("/api/v1/merchant/changes")
                        .header(MERCHANT_HEADER, merchant.getId().toString())
                        .param("status", "INVALID"))
                .andExpect(status().isBadRequest())
                .andExpect(jsonPath("$.code").value("VALIDATION_FAILED"));

        MvcResult replay = createPublicChange(merchant.getId(), "create-product-key", productBody);
        assertThat(replay.getResponse().getStatus()).isEqualTo(200);
        assertThat(JsonPath.<String>read(responseBody(replay), "$.id")).isEqualTo(productChangeId);
        assertThat(stagedChangeRepository.count()).isEqualTo(5);

        MvcResult idempotencyConflict = createPublicChange(
                otherMerchant.getId(), "create-product-key", productBody);
        assertError(idempotencyConflict, 409, "IDEMPOTENCY_CONFLICT");
        MvcResult missingKey = createPublicChange(merchant.getId(), null, productBody);
        assertError(missingKey, 400, "VALIDATION_FAILED");

        MvcResult internalCreated = createInternalChange(merchant.getId(), "agent-create-key",
                targetBody("CAMPAIGN_UPSERT", "MARKETING_ITEM", null, null, """
                        {"name":"Agent 活动","status":"DRAFT","content":{"headline":"Agent"}}
                        """));
        assertThat(internalCreated.getResponse().getStatus()).isEqualTo(201);
        String internalCreatedBody = responseBody(internalCreated);
        String agentChangeId = JsonPath.<String>read(internalCreatedBody, "$.id");
        assertThat(JsonPath.<String>read(internalCreatedBody, "$.requestedByType")).isEqualTo("AGENT");
        assertThat(JsonPath.<String>read(internalCreatedBody, "$.requestedById"))
                .isEqualTo(merchant.getId().toString());
        assertThat(stagedChangeRepository.count()).isEqualTo(6);

        mockMvc.perform(get("/internal/v1/merchants/{merchantId}/changes", merchant.getId())
                        .header(MERCHANT_HEADER, merchant.getId().toString())
                        .header(INTERNAL_TOKEN_HEADER, BACKEND_TOKEN))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.items.length()").value(6));
        mockMvc.perform(get("/internal/v1/merchants/{merchantId}/changes/{changeId}",
                        merchant.getId(), agentChangeId)
                        .header(MERCHANT_HEADER, merchant.getId().toString())
                        .header(INTERNAL_TOKEN_HEADER, BACKEND_TOKEN))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.id").value(agentChangeId))
                .andExpect(jsonPath("$.status").value("PENDING"));
        mockMvc.perform(get("/internal/v1/merchants/{merchantId}/changes/{changeId}",
                        merchant.getId(), agentChangeId)
                        .header(MERCHANT_HEADER, otherMerchant.getId().toString())
                        .header(INTERNAL_TOKEN_HEADER, BACKEND_TOKEN))
                .andExpect(status().isForbidden())
                .andExpect(jsonPath("$.code").value("FORBIDDEN"));
        mockMvc.perform(post("/internal/v1/merchants/{merchantId}/changes/{changeId}/approve",
                        merchant.getId(), agentChangeId)
                        .header(MERCHANT_HEADER, merchant.getId().toString())
                        .header(INTERNAL_TOKEN_HEADER, BACKEND_TOKEN)
                        .header(IDEMPOTENCY_KEY_HEADER, "internal-approve-key"))
                .andExpect(status().isNotFound());

        MvcResult unknownField = createPublicChange(merchant.getId(), "bad-unknown-field",
                targetBody("PRODUCT_UPDATE", "PRODUCT", product.getId(), product.getVersion(), """
                        {"title":"x","bogus":1}
                        """));
        assertError(unknownField, 400, "VALIDATION_FAILED");
        MvcResult stale = createPublicChange(merchant.getId(), "bad-stale-version",
                targetBody("PRODUCT_UPDATE", "PRODUCT", product.getId(),
                        product.getVersion() + 1, productPayload));
        assertError(stale, 409, "STALE_TARGET_VERSION");
        MvcResult missingBaseVersion = createPublicChange(merchant.getId(), "bad-missing-version",
                targetBody("PRODUCT_UPDATE", "PRODUCT", product.getId(), null, productPayload));
        assertError(missingBaseVersion, 400, "VALIDATION_FAILED");
        MvcResult badRule = createPublicChange(merchant.getId(), "bad-promotion-rule",
                targetBody("PROMOTION_UPSERT", "MARKETING_ITEM", null, null, """
                        {"name":"坏促销","status":"ACTIVE",
                         "rule":{"type":"PERCENT_OFF","percentOff":200},
                         "content":{"title":"x"}}
                        """));
        assertError(badRule, 400, "VALIDATION_FAILED");
        MvcResult campaignRule = createPublicChange(merchant.getId(), "bad-campaign-rule",
                targetBody("CAMPAIGN_UPSERT", "MARKETING_ITEM", null, null, """
                        {"name":"坏活动","status":"ACTIVE",
                         "rule":{"type":"FIXED_AMOUNT_OFF","amountOffMinor":100},
                         "content":{"headline":"x"}}
                        """));
        assertError(campaignRule, 400, "VALIDATION_FAILED");
        MvcResult newWithBaseVersion = createPublicChange(merchant.getId(), "bad-new-base-version",
                targetBody("PROMOTION_UPSERT", "MARKETING_ITEM", null, 1, promotionPayload));
        assertError(newWithBaseVersion, 400, "VALIDATION_FAILED");
        MvcResult targetTypeMismatch = createPublicChange(merchant.getId(), "bad-target-type",
                targetBody("PRODUCT_UPDATE", "MARKETING_ITEM", product.getId(),
                        product.getVersion(), productPayload));
        assertError(targetTypeMismatch, 400, "VALIDATION_FAILED");
        assertThat(stagedChangeRepository.count()).isEqualTo(6);
    }

    @Test
    void approvalAppliesAllFiveChangeTypesWithEventsAndAuditTrail() throws Exception {
        Instant now = Instant.now();
        Merchant merchant = saveMerchant("审批商家");
        Product product = saveProduct(merchant, "待更新商品", ProductStatus.ACTIVE);
        ProductVariant variant = saveVariant(product, "SKU-APR-1", 1000L, 5, 2, VariantStatus.ACTIVE);

        MvcResult productCreated = createPublicChange(merchant.getId(), "approve-create-product",
                targetBody("PRODUCT_UPDATE", "PRODUCT", product.getId(), product.getVersion(), """
                        {"title":"审批后商品","description":"审批后描述"}
                        """));
        String productChangeId = JsonPath.<String>read(responseBody(productCreated), "$.id");
        MvcResult productApproved = approvePublic(
                merchant.getId(), UUID.fromString(productChangeId), "approve-product-key", "同意上架");
        assertThat(productApproved.getResponse().getStatus()).isEqualTo(200);
        String productApprovedBody = responseBody(productApproved);
        assertThat(JsonPath.<String>read(productApprovedBody, "$.status")).isEqualTo("APPLIED");
        assertThat(JsonPath.<String>read(productApprovedBody, "$.decidedBy"))
                .isEqualTo(merchant.getId().toString());
        assertThat(JsonPath.<String>read(productApprovedBody, "$.decisionNote")).isEqualTo("同意上架");
        assertThat(JsonPath.<Object>read(productApprovedBody, "$.decidedAt")).isNotNull();
        assertThat(JsonPath.<Object>read(productApprovedBody, "$.appliedAt")).isNotNull();
        assertThat(JsonPath.<Object>read(productApprovedBody, "$.currentTarget")).isNull();
        assertThat(JsonPath.<List<Object>>read(productApprovedBody, "$.diff")).isEmpty();
        Product updatedProduct = productRepository.findById(product.getId()).orElseThrow();
        assertThat(updatedProduct.getTitle()).isEqualTo("审批后商品");
        assertThat(updatedProduct.getDescription()).isEqualTo("审批后描述");
        assertThat(updatedProduct.getVersion()).isEqualTo(2);
        assertThat(outboxEventRepository.count()).isZero();

        MvcResult priceCreated = createPublicChange(merchant.getId(), "approve-create-price",
                targetBody("VARIANT_PRICE_UPDATE", "PRODUCT_VARIANT", variant.getId(),
                        variant.getVersion(), """
                                {"priceMinor":1234,"currency":"CNY"}
                                """));
        String priceChangeId = JsonPath.<String>read(responseBody(priceCreated), "$.id");
        MvcResult priceApproved = approvePublic(
                merchant.getId(), UUID.fromString(priceChangeId), "approve-price-key", null);
        assertThat(priceApproved.getResponse().getStatus()).isEqualTo(200);
        assertThat(JsonPath.<String>read(responseBody(priceApproved), "$.status")).isEqualTo("APPLIED");
        List<OutboxEvent> priceEvents = eventsByType("price.changed");
        assertThat(priceEvents).hasSize(1);
        OutboxEvent priceEvent = priceEvents.get(0);
        assertThat(priceEvent.getPayload().keySet()).containsExactlyInAnyOrder(
                "variantId", "merchantId", "oldPriceMinor", "newPriceMinor", "currency", "occurredAt");
        assertThat(payloadText(priceEvent, "variantId")).isEqualTo(variant.getId().toString());
        assertThat(priceEvent.getMerchantId()).isEqualTo(merchant.getId());
        assertThat(priceEvent.getCustomerId()).isNull();
        assertThat(payloadNumber(priceEvent, "oldPriceMinor")).isEqualTo(1000);
        assertThat(payloadNumber(priceEvent, "newPriceMinor")).isEqualTo(1234);
        assertThat(payloadText(priceEvent, "currency")).isEqualTo("CNY");
        ProductVariant priceUpdated = variantRepository.findById(variant.getId()).orElseThrow();
        assertThat(priceUpdated.getPriceMinor()).isEqualTo(1234);
        assertThat(priceUpdated.getVersion()).isEqualTo(2);

        MvcResult priceReplay = approvePublic(
                merchant.getId(), UUID.fromString(priceChangeId), "approve-price-replay-key", null);
        assertThat(priceReplay.getResponse().getStatus()).isEqualTo(200);
        assertThat(JsonPath.<String>read(responseBody(priceReplay), "$.id")).isEqualTo(priceChangeId);
        assertThat(variantRepository.findById(variant.getId()).orElseThrow().getVersion()).isEqualTo(2);
        assertThat(eventsByType("price.changed")).hasSize(1);
        assertError(rejectPublic(merchant.getId(), UUID.fromString(priceChangeId),
                "reject-applied-key", null, null), 409, "CONFLICT");

        ProductVariant beforeInventory = variantRepository.findById(variant.getId()).orElseThrow();
        MvcResult inventoryCreated = createPublicChange(merchant.getId(), "approve-create-inventory",
                targetBody("INVENTORY_ADJUST", "PRODUCT_VARIANT", variant.getId(),
                        beforeInventory.getVersion(), """
                                {"availableQty":4,"safetyStock":3}
                                """));
        String inventoryChangeId = JsonPath.<String>read(responseBody(inventoryCreated), "$.id");
        MvcResult inventoryApproved = approvePublic(
                merchant.getId(), UUID.fromString(inventoryChangeId), "approve-inventory-key", null);
        assertThat(inventoryApproved.getResponse().getStatus()).isEqualTo(200);
        assertThat(JsonPath.<String>read(responseBody(inventoryApproved), "$.status")).isEqualTo("APPLIED");
        List<OutboxEvent> inventoryEvents = eventsByType("inventory.level.changed");
        assertThat(inventoryEvents).hasSize(1);
        OutboxEvent inventoryEvent = inventoryEvents.get(0);
        assertThat(inventoryEvent.getPayload().keySet()).containsExactlyInAnyOrder(
                "variantId", "merchantId", "availableQty", "previousQty", "safetyStock",
                "reason", "occurredAt");
        assertThat(payloadText(inventoryEvent, "variantId")).isEqualTo(variant.getId().toString());
        assertThat(inventoryEvent.getMerchantId()).isEqualTo(merchant.getId());
        assertThat(inventoryEvent.getCustomerId()).isNull();
        assertThat(payloadNumber(inventoryEvent, "availableQty")).isEqualTo(4);
        assertThat(payloadNumber(inventoryEvent, "previousQty")).isEqualTo(5);
        assertThat(payloadNumber(inventoryEvent, "safetyStock")).isEqualTo(3);
        assertThat(payloadText(inventoryEvent, "reason")).isEqualTo("INVENTORY_ADJUST");
        ProductVariant inventoryUpdated = variantRepository.findById(variant.getId()).orElseThrow();
        assertThat(inventoryUpdated.getAvailableQty()).isEqualTo(4);
        assertThat(inventoryUpdated.getSafetyStock()).isEqualTo(3);
        assertThat(inventoryUpdated.getVersion()).isEqualTo(3);

        String startsAt = now.plus(1, ChronoUnit.HOURS).toString();
        String endsAt = now.plus(2, ChronoUnit.HOURS).toString();
        MvcResult promotionCreated = createPublicChange(merchant.getId(), "approve-create-promotion",
                targetBody("PROMOTION_UPSERT", "MARKETING_ITEM", null, null, """
                        {"name":"新促销","status":"ACTIVE","startsAt":"%s","endsAt":"%s",
                         "rule":{"type":"FIXED_AMOUNT_OFF","amountOffMinor":1500},
                         "content":{"title":"促销文案"}}
                        """.formatted(startsAt, endsAt)));
        String promotionChangeId = JsonPath.<String>read(responseBody(promotionCreated), "$.id");
        MvcResult promotionApproved = approvePublic(
                merchant.getId(), UUID.fromString(promotionChangeId), "approve-promotion-key", null);
        assertThat(promotionApproved.getResponse().getStatus()).isEqualTo(200);
        assertThat(JsonPath.<String>read(responseBody(promotionApproved), "$.status")).isEqualTo("APPLIED");
        List<OutboxEvent> promotionEvents = eventsByType("promotion.activated");
        assertThat(promotionEvents).hasSize(1);
        OutboxEvent promotionEvent = promotionEvents.get(0);
        assertThat(promotionEvent.getPayload().keySet()).containsExactlyInAnyOrder(
                "promotionId", "merchantId", "name", "startsAt", "endsAt", "occurredAt");
        String newPromotionId = payloadText(promotionEvent, "promotionId");
        assertThat(promotionEvent.getMerchantId()).isEqualTo(merchant.getId());
        assertThat(promotionEvent.getCustomerId()).isNull();
        assertThat(payloadText(promotionEvent, "name")).isEqualTo("新促销");
        MarketingItem newPromotion = marketingItemRepository.findById(UUID.fromString(newPromotionId))
                .orElseThrow();
        assertThat(newPromotion.getKind()).isEqualTo(MarketingItemKind.PROMOTION);
        assertThat(newPromotion.getStatus()).isEqualTo(MarketingItemStatus.ACTIVE);
        assertThat(newPromotion.getName()).isEqualTo("新促销");
        assertThat(newPromotion.getVersion()).isEqualTo(1);
        assertThat(newPromotion.getRule()).containsEntry("amountOffMinor", 1500);

        MvcResult promotionUpdateCreated = createPublicChange(merchant.getId(), "approve-update-promotion",
                targetBody("PROMOTION_UPSERT", "MARKETING_ITEM", newPromotion.getId(), 1, """
                        {"name":"更新促销","status":"ACTIVE","startsAt":"%s","endsAt":"%s",
                         "rule":{"type":"PERCENT_OFF","percentOff":10},
                         "content":{"title":"更新文案"}}
                        """.formatted(startsAt, endsAt)));
        assertThat(promotionUpdateCreated.getResponse().getStatus()).isEqualTo(201);
        String promotionUpdateChangeId = JsonPath.<String>read(
                responseBody(promotionUpdateCreated), "$.id");
        MvcResult promotionUpdateApproved = approvePublic(merchant.getId(),
                UUID.fromString(promotionUpdateChangeId), "approve-promotion-update-key", null);
        assertThat(promotionUpdateApproved.getResponse().getStatus()).isEqualTo(200);
        assertThat(eventsByType("promotion.activated")).hasSize(2);
        MarketingItem updatedPromotion = marketingItemRepository.findById(newPromotion.getId())
                .orElseThrow();
        assertThat(updatedPromotion.getName()).isEqualTo("更新促销");
        assertThat(updatedPromotion.getVersion()).isEqualTo(2);
        assertThat(updatedPromotion.getRule()).containsEntry("type", "PERCENT_OFF");
        assertThat(updatedPromotion.getRule()).containsEntry("percentOff", 10);

        MvcResult campaignCreated = createPublicChange(merchant.getId(), "approve-create-campaign",
                targetBody("CAMPAIGN_UPSERT", "MARKETING_ITEM", null, null, """
                        {"name":"新活动","status":"DRAFT","content":{"headline":"活动"}}
                        """));
        String campaignChangeId = JsonPath.<String>read(responseBody(campaignCreated), "$.id");
        MvcResult campaignApproved = approvePublic(
                merchant.getId(), UUID.fromString(campaignChangeId), "approve-campaign-key", null);
        assertThat(campaignApproved.getResponse().getStatus()).isEqualTo(200);
        MarketingItem newCampaign = marketingItemRepository
                .findByMerchantIdAndKindOrderByCreatedAtDescIdDesc(
                        merchant.getId(), MarketingItemKind.CAMPAIGN)
                .stream()
                .filter(item -> "新活动".equals(item.getName()))
                .findFirst()
                .orElseThrow();
        assertThat(newCampaign.getKind()).isEqualTo(MarketingItemKind.CAMPAIGN);
        assertThat(newCampaign.getStatus()).isEqualTo(MarketingItemStatus.DRAFT);
        assertThat(newCampaign.getVersion()).isEqualTo(1);

        MvcResult campaignUpdateCreated = createPublicChange(merchant.getId(), "approve-update-campaign",
                targetBody("CAMPAIGN_UPSERT", "MARKETING_ITEM", newCampaign.getId(), 1, """
                        {"name":"更新活动","status":"ACTIVE",
                         "content":{"headline":"更新活动"}}
                        """));
        assertThat(campaignUpdateCreated.getResponse().getStatus()).isEqualTo(201);
        String campaignUpdateChangeId = JsonPath.<String>read(
                responseBody(campaignUpdateCreated), "$.id");
        MvcResult campaignUpdateApproved = approvePublic(merchant.getId(),
                UUID.fromString(campaignUpdateChangeId), "approve-campaign-update-key", null);
        assertThat(campaignUpdateApproved.getResponse().getStatus()).isEqualTo(200);
        MarketingItem updatedCampaign = marketingItemRepository.findById(newCampaign.getId())
                .orElseThrow();
        assertThat(updatedCampaign.getName()).isEqualTo("更新活动");
        assertThat(updatedCampaign.getStatus()).isEqualTo(MarketingItemStatus.ACTIVE);
        assertThat(updatedCampaign.getVersion()).isEqualTo(2);

        assertThat(eventsByType("promotion.activated")).hasSize(2);
        assertThat(eventsByType("price.changed")).hasSize(1);
        assertThat(eventsByType("inventory.level.changed")).hasSize(1);
        assertThat(outboxEventRepository.count()).isEqualTo(4);
    }

    @Test
    void rejectionExpiryStaleVersionIdempotencyAndPermissionsAreStable() throws Exception {
        Merchant merchant = saveMerchant("审批权限商家");
        Merchant otherMerchant = saveMerchant("其他商家");
        Customer customer = saveCustomer(merchant);
        Product product = saveProduct(merchant, "拒绝测试商品", ProductStatus.ACTIVE);
        ProductVariant variant = saveVariant(product, "SKU-EDGE-1", 1000L, 5, 2, VariantStatus.ACTIVE);

        MvcResult rejectedCreated = createPublicChange(merchant.getId(), "edge-reject-create",
                targetBody("PRODUCT_UPDATE", "PRODUCT", product.getId(), product.getVersion(), """
                        {"title":"第一次修改"}
                        """));
        String rejectedId = JsonPath.<String>read(responseBody(rejectedCreated), "$.id");
        assertError(rejectPublic(merchant.getId(), UUID.fromString(rejectedId),
                null, "缺少幂等键", null), 400, "VALIDATION_FAILED");
        MvcResult rejected = rejectPublic(merchant.getId(), UUID.fromString(rejectedId),
                "edge-reject-key", "不需要", null);
        assertThat(rejected.getResponse().getStatus()).isEqualTo(200);
        String rejectedBody = responseBody(rejected);
        assertThat(JsonPath.<String>read(rejectedBody, "$.status")).isEqualTo("REJECTED");
        assertThat(JsonPath.<String>read(rejectedBody, "$.decidedBy"))
                .isEqualTo(merchant.getId().toString());
        assertThat(JsonPath.<String>read(rejectedBody, "$.decisionNote")).isEqualTo("不需要");
        assertThat(JsonPath.<Object>read(rejectedBody, "$.decidedAt")).isNotNull();
        assertThat(JsonPath.<Object>read(rejectedBody, "$.appliedAt")).isNull();
        Product productAfterReject = productRepository.findById(product.getId()).orElseThrow();
        assertThat(productAfterReject.getTitle()).isEqualTo("拒绝测试商品");
        assertThat(productAfterReject.getVersion()).isEqualTo(1);
        assertThat(outboxEventRepository.count()).isZero();
        MvcResult rejectReplay = rejectPublic(merchant.getId(), UUID.fromString(rejectedId),
                "edge-reject-replay-key", null, null);
        assertThat(rejectReplay.getResponse().getStatus()).isEqualTo(200);
        assertThat(JsonPath.<String>read(responseBody(rejectReplay), "$.id")).isEqualTo(rejectedId);
        assertThat(outboxEventRepository.count()).isZero();
        assertError(approvePublic(merchant.getId(), UUID.fromString(rejectedId),
                "edge-approve-rejected-key", null), 409, "CONFLICT");

        MvcResult approvedCreated = createPublicChange(merchant.getId(), "edge-approve-create",
                targetBody("PRODUCT_UPDATE", "PRODUCT", product.getId(), product.getVersion(), """
                        {"title":"第二次修改"}
                        """));
        String approvedId = JsonPath.<String>read(responseBody(approvedCreated), "$.id");
        assertError(approvePublic(merchant.getId(), UUID.fromString(approvedId), null, null),
                400, "VALIDATION_FAILED");
        assertThat(stagedChangeRepository.findById(UUID.fromString(approvedId)).orElseThrow()
                .getStatus()).isEqualTo(StagedChangeStatus.PENDING);
        MvcResult approved = approvePublic(merchant.getId(), UUID.fromString(approvedId),
                "edge-approve-key", null);
        assertThat(approved.getResponse().getStatus()).isEqualTo(200);
        assertThat(JsonPath.<String>read(responseBody(approved), "$.status")).isEqualTo("APPLIED");
        Product productAfterApprove = productRepository.findById(product.getId()).orElseThrow();
        assertThat(productAfterApprove.getTitle()).isEqualTo("第二次修改");
        assertThat(productAfterApprove.getVersion()).isEqualTo(2);
        assertThat(outboxEventRepository.count()).isZero();
        MvcResult approveReplay = approvePublic(merchant.getId(), UUID.fromString(approvedId),
                "edge-approve-replay-key", null);
        assertThat(approveReplay.getResponse().getStatus()).isEqualTo(200);
        assertThat(JsonPath.<String>read(responseBody(approveReplay), "$.id")).isEqualTo(approvedId);
        assertThat(productRepository.findById(product.getId()).orElseThrow().getVersion()).isEqualTo(2);
        assertThat(outboxEventRepository.count()).isZero();
        assertError(rejectPublic(merchant.getId(), UUID.fromString(approvedId),
                "edge-reject-applied-key", null, null), 409, "CONFLICT");

        MvcResult permissionCreated = createPublicChange(merchant.getId(), "edge-permission-create",
                targetBody("PRODUCT_UPDATE", "PRODUCT", product.getId(),
                        productAfterApprove.getVersion(), """
                                {"title":"第三次修改"}
                                """));
        String permissionId = JsonPath.<String>read(responseBody(permissionCreated), "$.id");
        MvcResult customerApprove = mockMvc.perform(
                        post("/api/v1/merchant/changes/{changeId}/approve", permissionId)
                                .header(CUSTOMER_HEADER, customer.getId().toString())
                                .header(IDEMPOTENCY_KEY_HEADER, "edge-customer-approve-key"))
                .andReturn();
        assertError(customerApprove, 403, "FORBIDDEN");
        assertError(approvePublic(otherMerchant.getId(), UUID.fromString(permissionId),
                "edge-other-merchant-key", null), 404, "NOT_FOUND");
        MvcResult noActorApprove = mockMvc.perform(
                        post("/api/v1/merchant/changes/{changeId}/approve", permissionId)
                                .header(IDEMPOTENCY_KEY_HEADER, "edge-no-actor-key"))
                .andReturn();
        assertError(noActorApprove, 401, "UNAUTHENTICATED");
        assertError(approvePublic(merchant.getId(), UUID.fromString(permissionId),
                "edge-internal-token-key", null, BACKEND_TOKEN), 403, "FORBIDDEN");
        assertError(rejectPublic(merchant.getId(), UUID.fromString(permissionId),
                "edge-internal-token-reject-key", null, BACKEND_TOKEN), 403, "FORBIDDEN");
        mockMvc.perform(post("/internal/v1/merchants/{merchantId}/changes/{changeId}/approve",
                        merchant.getId(), permissionId)
                        .header(MERCHANT_HEADER, merchant.getId().toString())
                        .header(INTERNAL_TOKEN_HEADER, BACKEND_TOKEN)
                        .header(IDEMPOTENCY_KEY_HEADER, "edge-internal-approve-key"))
                .andExpect(status().isNotFound());
        assertThat(stagedChangeRepository.findById(UUID.fromString(permissionId)).orElseThrow()
                .getStatus()).isEqualTo(StagedChangeStatus.PENDING);
        assertThat(productRepository.findById(product.getId()).orElseThrow().getVersion()).isEqualTo(2);
        mockMvc.perform(get("/api/v1/merchant/changes/{changeId}", permissionId)
                        .header(MERCHANT_HEADER, otherMerchant.getId().toString()))
                .andExpect(status().isNotFound())
                .andExpect(jsonPath("$.code").value("NOT_FOUND"));
        mockMvc.perform(get("/internal/v1/merchants/{merchantId}/changes/{changeId}",
                        otherMerchant.getId(), permissionId)
                        .header(MERCHANT_HEADER, otherMerchant.getId().toString())
                        .header(INTERNAL_TOKEN_HEADER, BACKEND_TOKEN))
                .andExpect(status().isNotFound())
                .andExpect(jsonPath("$.code").value("NOT_FOUND"));
        mockMvc.perform(get("/api/v1/merchant/changes/{changeId}", permissionId)
                        .header(MERCHANT_HEADER, merchant.getId().toString()))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.status").value("PENDING"));

        MvcResult expiredCreated = createPublicChange(merchant.getId(), "edge-expired-create",
                targetBody("PRODUCT_UPDATE", "PRODUCT", product.getId(),
                        productAfterApprove.getVersion(), """
                                {"title":"过期修改"}
                                """));
        String expiredId = JsonPath.<String>read(responseBody(expiredCreated), "$.id");
        jdbcTemplate.update("UPDATE staged_changes SET expires_at = ? WHERE id = ?::uuid",
                Timestamp.from(Instant.now().minus(1, ChronoUnit.HOURS)), expiredId);
        assertError(approvePublic(merchant.getId(), UUID.fromString(expiredId),
                "edge-expired-approve-key", null), 409, "CONFLICT");
        assertThat(stagedChangeRepository.findById(UUID.fromString(expiredId)).orElseThrow()
                .getStatus()).isEqualTo(StagedChangeStatus.EXPIRED);
        mockMvc.perform(get("/api/v1/merchant/changes/{changeId}", expiredId)
                        .header(MERCHANT_HEADER, merchant.getId().toString()))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.status").value("EXPIRED"));
        assertError(approvePublic(merchant.getId(), UUID.fromString(expiredId),
                "edge-expired-approve-again-key", null), 409, "CONFLICT");
        assertError(rejectPublic(merchant.getId(), UUID.fromString(expiredId),
                "edge-expired-reject-key", null, null), 409, "CONFLICT");
        Product productAfterExpiry = productRepository.findById(product.getId()).orElseThrow();
        assertThat(productAfterExpiry.getTitle()).isEqualTo("第二次修改");
        assertThat(productAfterExpiry.getVersion()).isEqualTo(2);

        MvcResult staleCreated = createPublicChange(merchant.getId(), "edge-stale-create",
                targetBody("VARIANT_PRICE_UPDATE", "PRODUCT_VARIANT", variant.getId(),
                        variant.getVersion(), """
                                {"priceMinor":2000,"currency":"CNY"}
                                """));
        String staleId = JsonPath.<String>read(responseBody(staleCreated), "$.id");
        jdbcTemplate.update("UPDATE product_variants SET version = version + 1 WHERE id = ?::uuid",
                variant.getId().toString());
        assertError(approvePublic(merchant.getId(), UUID.fromString(staleId),
                "edge-stale-approve-key", null), 409, "STALE_TARGET_VERSION");
        assertThat(stagedChangeRepository.findById(UUID.fromString(staleId)).orElseThrow()
                .getStatus()).isEqualTo(StagedChangeStatus.PENDING);
        assertThat(variantRepository.findById(variant.getId()).orElseThrow().getPriceMinor())
                .isEqualTo(1000);
        assertThat(outboxEventRepository.count()).isZero();
    }

    @Test
    void concurrentApprovalOfTwoChangesForSameTargetAllowsAtMostOneSuccess() throws Exception {
        Merchant merchant = saveMerchant("并发审批商家");
        Product product = saveProduct(merchant, "并发商品", ProductStatus.ACTIVE);
        ProductVariant variant = saveVariant(product, "SKU-CONC-1", 1000L, 5, 2, VariantStatus.ACTIVE);
        MvcResult firstCreated = createPublicChange(merchant.getId(), "conc-create-one",
                targetBody("VARIANT_PRICE_UPDATE", "PRODUCT_VARIANT", variant.getId(),
                        variant.getVersion(), """
                                {"priceMinor":1111,"currency":"CNY"}
                                """));
        MvcResult secondCreated = createPublicChange(merchant.getId(), "conc-create-two",
                targetBody("VARIANT_PRICE_UPDATE", "PRODUCT_VARIANT", variant.getId(),
                        variant.getVersion(), """
                                {"priceMinor":2222,"currency":"CNY"}
                                """));
        String firstChangeId = JsonPath.<String>read(responseBody(firstCreated), "$.id");
        String secondChangeId = JsonPath.<String>read(responseBody(secondCreated), "$.id");
        ExecutorService executor = Executors.newFixedThreadPool(2);
        CountDownLatch ready = new CountDownLatch(2);
        CountDownLatch go = new CountDownLatch(1);
        try {
            Future<MvcResult> first = executor.submit(() -> {
                ready.countDown();
                go.await(5, TimeUnit.SECONDS);
                return approvePublic(merchant.getId(), UUID.fromString(firstChangeId),
                        "conc-approve-one", null);
            });
            Future<MvcResult> second = executor.submit(() -> {
                ready.countDown();
                go.await(5, TimeUnit.SECONDS);
                return approvePublic(merchant.getId(), UUID.fromString(secondChangeId),
                        "conc-approve-two", null);
            });
            assertThat(ready.await(5, TimeUnit.SECONDS)).isTrue();
            go.countDown();
            MvcResult firstResult = first.get(30, TimeUnit.SECONDS);
            MvcResult secondResult = second.get(30, TimeUnit.SECONDS);
            List<Integer> statuses = List.of(
                    firstResult.getResponse().getStatus(),
                    secondResult.getResponse().getStatus());
            assertThat(statuses).containsExactlyInAnyOrder(200, 409);
            MvcResult loser = firstResult.getResponse().getStatus() == 409
                    ? firstResult
                    : secondResult;
            assertError(loser, 409, "STALE_TARGET_VERSION");
            StagedChange firstChange = stagedChangeRepository
                    .findById(UUID.fromString(firstChangeId)).orElseThrow();
            StagedChange secondChange = stagedChangeRepository
                    .findById(UUID.fromString(secondChangeId)).orElseThrow();
            assertThat(List.of(firstChange.getStatus(), secondChange.getStatus()))
                    .containsExactlyInAnyOrder(StagedChangeStatus.APPLIED, StagedChangeStatus.PENDING);
            StagedChange applied = firstChange.getStatus() == StagedChangeStatus.APPLIED
                    ? firstChange
                    : secondChange;
            StagedChange pending = firstChange.getStatus() == StagedChangeStatus.PENDING
                    ? firstChange
                    : secondChange;
            ProductVariant updated = variantRepository.findById(variant.getId()).orElseThrow();
            assertThat(updated.getVersion()).isEqualTo(2);
            assertThat(updated.getPriceMinor()).isIn(1111L, 2222L);
            assertThat(((Number) applied.getProposedPayload().get("priceMinor")).longValue())
                    .isEqualTo(updated.getPriceMinor());
            assertThat(pending.getStatus()).isEqualTo(StagedChangeStatus.PENDING);
            List<OutboxEvent> priceEvents = eventsByType("price.changed");
            assertThat(priceEvents).hasSize(1);
            assertThat(payloadNumber(priceEvents.get(0), "newPriceMinor"))
                    .isEqualTo(updated.getPriceMinor());
        } finally {
            go.countDown();
            executor.shutdownNow();
        }
    }

    private void assertError(MvcResult result, int expectedStatus, String expectedCode)
            throws Exception {
        assertThat(result.getResponse().getStatus()).isEqualTo(expectedStatus);
        assertThat(JsonPath.<String>read(responseBody(result), "$.code"))
                .isEqualTo(expectedCode);
    }

    private Merchant saveMerchant(String name) {
        return saveMerchant(name, List.of());
    }

    private Merchant saveMerchant(String name, List<Map<String, Object>> policies) {
        return merchantRepository.save(new Merchant(
                UUID.randomUUID(), name, "Asia/Shanghai", "CNY", policies));
    }

    private Customer saveCustomer(Merchant merchant) {
        return customerRepository.save(new Customer(UUID.randomUUID(), merchant, "测试客户"));
    }

    private Product saveProduct(Merchant merchant, String title, ProductStatus status) {
        return productRepository.save(new Product(
                UUID.randomUUID(), merchant, title, "测试分类", "测试描述",
                List.of(), Map.of(), status));
    }

    private ProductVariant saveVariant(Product product, String sku, long priceMinor,
            int availableQty, int safetyStock, VariantStatus status) {
        return variantRepository.save(new ProductVariant(
                UUID.randomUUID(), product, sku, "规格 " + sku, Map.of("颜色", "标准"),
                priceMinor, "CNY", availableQty, safetyStock, status));
    }

    private MarketingItem saveMarketingItem(Merchant merchant, MarketingItemKind kind, String name,
            MarketingItemStatus status, Instant startsAt, Instant endsAt,
            Map<String, Object> rule, Map<String, Object> content) {
        return marketingItemRepository.save(new MarketingItem(
                UUID.randomUUID(), merchant.getId(), kind, name, status, startsAt, endsAt, rule, content));
    }

    private StagedChange savePendingChange(Merchant merchant, Product product, String title) {
        return stagedChangeRepository.save(new StagedChange(
                UUID.randomUUID(),
                merchant.getId(),
                ChangeType.PRODUCT_UPDATE,
                ChangeTargetType.PRODUCT,
                product.getId(),
                Map.of("title", title),
                "集成测试待审批变更",
                RequestedByType.HUMAN,
                merchant.getId(),
                "it-pending-" + UUID.randomUUID(),
                product.getVersion(),
                Instant.now().plus(1, ChronoUnit.DAYS)));
    }

    private Map<String, Object> orderItem(Product product, ProductVariant variant, int quantity) {
        Map<String, Object> item = new LinkedHashMap<>();
        item.put("productId", product.getId());
        item.put("variantId", variant.getId());
        item.put("sku", variant.getSku());
        item.put("productTitle", product.getTitle());
        item.put("variantTitle", variant.getTitle());
        item.put("imageKey", null);
        item.put("unitPriceMinor", variant.getPriceMinor());
        item.put("quantity", quantity);
        item.put("lineTotalMinor", variant.getPriceMinor() * quantity);
        item.put("currency", variant.getCurrency());
        return item;
    }

    private Order saveOrder(Merchant merchant, Customer customer, OrderStatus status,
            List<Map<String, Object>> items, Instant createdAt) {
        long subtotal = items.stream()
                .mapToLong(item -> ((Number) item.get("lineTotalMinor")).longValue())
                .sum();
        Order order = new Order(
                UUID.randomUUID(), customer.getId(), merchant.getId(), status,
                subtotal, 0L, subtotal, merchant.getCurrency(), items,
                "it-order-" + UUID.randomUUID());
        orderRepository.saveAndFlush(order);
        if (createdAt != null) {
            jdbcTemplate.update(
                    "UPDATE orders SET created_at = ?, confirmed_at = ? WHERE id = ?::uuid",
                    Timestamp.from(createdAt),
                    status == OrderStatus.CONFIRMED ? Timestamp.from(createdAt) : null,
                    order.getId().toString());
        }
        return order;
    }

    private MvcResult createPublicChange(UUID merchantId, String idempotencyKey, String body)
            throws Exception {
        MockHttpServletRequestBuilder request = post("/api/v1/merchant/changes")
                .header(MERCHANT_HEADER, merchantId.toString())
                .contentType(MediaType.APPLICATION_JSON)
                .content(body);
        if (idempotencyKey != null) {
            request.header(IDEMPOTENCY_KEY_HEADER, idempotencyKey);
        }
        return mockMvc.perform(request).andReturn();
    }

    private MvcResult createInternalChange(UUID merchantId, String idempotencyKey, String body)
            throws Exception {
        MockHttpServletRequestBuilder request = post(
                        "/internal/v1/merchants/{merchantId}/changes", merchantId)
                .header(MERCHANT_HEADER, merchantId.toString())
                .header(INTERNAL_TOKEN_HEADER, BACKEND_TOKEN)
                .contentType(MediaType.APPLICATION_JSON)
                .content(body);
        if (idempotencyKey != null) {
            request.header(IDEMPOTENCY_KEY_HEADER, idempotencyKey);
        }
        return mockMvc.perform(request).andReturn();
    }

    private MvcResult approvePublic(UUID merchantId, UUID changeId, String idempotencyKey,
            String note, String internalToken) throws Exception {
        MockHttpServletRequestBuilder request = post(
                        "/api/v1/merchant/changes/{changeId}/approve", changeId)
                .header(MERCHANT_HEADER, merchantId.toString());
        if (idempotencyKey != null) {
            request.header(IDEMPOTENCY_KEY_HEADER, idempotencyKey);
        }
        if (internalToken != null) {
            request.header(INTERNAL_TOKEN_HEADER, internalToken);
        }
        if (note != null) {
            request.contentType(MediaType.APPLICATION_JSON)
                    .content("{\"note\":\"" + note + "\"}");
        }
        return mockMvc.perform(request).andReturn();
    }

    private MvcResult approvePublic(UUID merchantId, UUID changeId, String idempotencyKey, String note)
            throws Exception {
        return approvePublic(merchantId, changeId, idempotencyKey, note, null);
    }

    private MvcResult rejectPublic(UUID merchantId, UUID changeId, String idempotencyKey,
            String note, String internalToken) throws Exception {
        MockHttpServletRequestBuilder request = post(
                        "/api/v1/merchant/changes/{changeId}/reject", changeId)
                .header(MERCHANT_HEADER, merchantId.toString());
        if (idempotencyKey != null) {
            request.header(IDEMPOTENCY_KEY_HEADER, idempotencyKey);
        }
        if (internalToken != null) {
            request.header(INTERNAL_TOKEN_HEADER, internalToken);
        }
        if (note != null) {
            request.contentType(MediaType.APPLICATION_JSON)
                    .content("{\"note\":\"" + note + "\"}");
        }
        return mockMvc.perform(request).andReturn();
    }

    private static String targetBody(String changeType, String targetType, UUID targetId,
            Integer baseVersion, String payloadJson) {
        StringBuilder body = new StringBuilder();
        body.append("{\"changeType\":\"").append(changeType)
                .append("\",\"targetType\":\"").append(targetType).append("\",");
        if (targetId != null) {
            body.append("\"targetId\":\"").append(targetId).append("\",");
        }
        if (baseVersion != null) {
            body.append("\"baseVersion\":").append(baseVersion).append(",");
        }
        body.append("\"rationale\":\"集成测试变更\",\"proposedPayload\":")
                .append(payloadJson).append("}");
        return body.toString();
    }

    private List<OutboxEvent> eventsByType(String eventType) {
        return outboxEventRepository.findAll().stream()
                .filter(event -> eventType.equals(event.getEventType()))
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
