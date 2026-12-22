package com.proactivecommerce.behavior;

import static org.assertj.core.api.Assertions.assertThat;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.put;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.content;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

import com.jayway.jsonpath.JsonPath;
import com.proactivecommerce.catalog.domain.Product;
import com.proactivecommerce.catalog.domain.ProductStatus;
import com.proactivecommerce.catalog.domain.ProductVariant;
import com.proactivecommerce.catalog.domain.VariantStatus;
import com.proactivecommerce.catalog.infrastructure.ProductRepository;
import com.proactivecommerce.catalog.infrastructure.ProductVariantRepository;
import com.proactivecommerce.common.outbox.OutboxEvent;
import com.proactivecommerce.common.outbox.OutboxEventRepository;
import com.proactivecommerce.common.outbox.OutboxPublisher;
import com.proactivecommerce.common.outbox.OutboxService;
import com.proactivecommerce.common.outbox.OutboxStatus;
import com.proactivecommerce.customer.domain.Customer;
import com.proactivecommerce.customer.infrastructure.CustomerRepository;
import com.proactivecommerce.merchant.domain.Merchant;
import com.proactivecommerce.merchant.infrastructure.MerchantRepository;
import com.sun.net.httpserver.HttpServer;
import java.io.IOException;
import java.net.InetSocketAddress;
import java.nio.charset.StandardCharsets;
import java.sql.Connection;
import java.sql.DriverManager;
import java.sql.SQLException;
import java.sql.Statement;
import java.sql.Timestamp;
import java.time.Instant;
import java.time.temporal.ChronoUnit;
import java.util.List;
import java.util.Map;
import java.util.UUID;
import java.util.concurrent.CopyOnWriteArrayList;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.atomic.AtomicInteger;
import java.util.concurrent.atomic.AtomicLong;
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
import org.springframework.transaction.PlatformTransactionManager;
import org.springframework.transaction.support.TransactionTemplate;

/**
 * T-07 integration tests: customer profile/consent, behavior events, internal
 * interests and the shared outbox publisher against real PostgreSQL and a
 * local stub HTTP server.
 */
@SpringBootTest
@AutoConfigureMockMvc
@ActiveProfiles("local")
class CustomerBehaviorOutboxIT {

    private static final String CUSTOMER_HEADER = "X-Demo-Customer-Id";
    private static final String MERCHANT_HEADER = "X-Demo-Merchant-Id";
    private static final String INTERNAL_TOKEN_HEADER = "X-Internal-Token";

    private static final String BASE_URL = requireEnv("COMMERCE_TEST_DATABASE_URL");
    private static final String USERNAME = requireEnv("COMMERCE_TEST_DATABASE_USERNAME");
    private static final String PASSWORD = requireEnv("COMMERCE_TEST_DATABASE_PASSWORD");
    private static final String BACKEND_TOKEN = requireEnv("INTERNAL_BACKEND_TOKEN");
    private static final String AGENT_TOKEN = requireEnv("INTERNAL_AGENT_TOKEN");
    private static final String EXPECTED_DATABASE = databaseName(BASE_URL);
    private static final String SCHEMA = "it_" + UUID.randomUUID().toString().replace("-", "").substring(0, 12);

    private static final HttpServer STUB;
    private static final ExecutorService STUB_EXECUTOR;
    private static final List<CapturedRequest> REQUESTS = new CopyOnWriteArrayList<>();
    private static final AtomicInteger STUB_STATUS = new AtomicInteger(202);
    private static final AtomicLong STUB_DELAY_MS = new AtomicLong();

    static {
        if ("commerce".equals(EXPECTED_DATABASE) || "agent".equals(EXPECTED_DATABASE)) {
            throw new ExceptionInInitializerError(
                    "Integration tests must not run against the business database: " + EXPECTED_DATABASE
                            + "; point COMMERCE_TEST_DATABASE_URL at a dedicated test database");
        }
        try (Connection connection = DriverManager.getConnection(BASE_URL, USERNAME, PASSWORD);
                Statement statement = connection.createStatement()) {
            statement.execute("CREATE SCHEMA " + SCHEMA);
        } catch (SQLException ex) {
            throw new ExceptionInInitializerError(ex);
        }
        try {
            STUB = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
            STUB.createContext("/internal/v1/events", exchange -> {
                String body = new String(exchange.getRequestBody().readAllBytes(), StandardCharsets.UTF_8);
                REQUESTS.add(new CapturedRequest(
                        exchange.getRequestHeaders().getFirst(INTERNAL_TOKEN_HEADER), body));
                long delay = STUB_DELAY_MS.get();
                if (delay > 0) {
                    try {
                        Thread.sleep(delay);
                    } catch (InterruptedException ex) {
                        Thread.currentThread().interrupt();
                    }
                }
                try {
                    exchange.sendResponseHeaders(STUB_STATUS.get(), -1);
                } catch (IOException ignored) {
                    // the client may have timed out while the delayed response was pending
                } finally {
                    exchange.close();
                }
            });
            STUB_EXECUTOR = Executors.newCachedThreadPool();
            STUB.setExecutor(STUB_EXECUTOR);
            STUB.start();
        } catch (IOException ex) {
            throw new ExceptionInInitializerError(ex);
        }
    }

    @DynamicPropertySource
    static void testProperties(DynamicPropertyRegistry registry) {
        registry.add("spring.datasource.url", CustomerBehaviorOutboxIT::jdbcUrlWithSchema);
        registry.add("spring.datasource.username", () -> USERNAME);
        registry.add("spring.datasource.password", () -> PASSWORD);
        registry.add("spring.flyway.schemas", () -> SCHEMA);
        registry.add("spring.flyway.default-schema", () -> SCHEMA);
        registry.add("spring.flyway.create-schemas", () -> "false");
        registry.add("spring.jpa.properties.hibernate.default_schema", () -> SCHEMA);
        registry.add("app.outbox.ai-base-url", () -> "http://127.0.0.1:" + STUB.getAddress().getPort());
        registry.add("app.outbox.poll-interval-ms", () -> "3600000");
        registry.add("app.outbox.initial-delay-ms", () -> "3600000");
        registry.add("app.outbox.max-attempts", () -> "2");
        registry.add("app.outbox.backoff-base-ms", () -> "5000");
        registry.add("app.outbox.backoff-max-ms", () -> "60000");
        registry.add("app.outbox.timeout-ms", () -> "300");
        registry.add("app.outbox.batch-size", () -> "20");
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
    private OutboxEventRepository outboxEventRepository;

    @Autowired
    private OutboxService outboxService;

    @Autowired
    private OutboxPublisher outboxPublisher;

    @Autowired
    private PlatformTransactionManager transactionManager;

    @AfterAll
    static void tearDown() {
        try {
            STUB.stop(0);
            STUB_EXECUTOR.shutdownNow();
        } finally {
            try (Connection connection = DriverManager.getConnection(BASE_URL, USERNAME, PASSWORD);
                    Statement statement = connection.createStatement()) {
                statement.execute("DROP SCHEMA IF EXISTS " + SCHEMA + " CASCADE");
            } catch (SQLException ex) {
                throw new IllegalStateException("Failed to drop integration test schema " + SCHEMA, ex);
            }
        }
    }

    @BeforeEach
    void resetState() {
        assertThat(jdbcTemplate.queryForObject("SELECT current_database()", String.class))
                .isEqualTo(EXPECTED_DATABASE);
        assertThat(jdbcTemplate.queryForObject("SELECT current_schema()", String.class))
                .isEqualTo(SCHEMA);
        jdbcTemplate.execute("TRUNCATE TABLE merchants CASCADE");
        REQUESTS.clear();
        STUB_STATUS.set(202);
        STUB_DELAY_MS.set(0);
    }

    @Test
    void demoSubjectsMustExistAndResolveToTheMatchingProfile() throws Exception {
        Merchant merchant = saveMerchant("主体商家");
        Customer customer = saveCustomer(merchant);
        String customerHeader = customer.getId().toString();
        String merchantHeader = merchant.getId().toString();

        mockMvc.perform(get("/api/v1/me").header(CUSTOMER_HEADER, UUID.randomUUID().toString()))
                .andExpect(status().isUnauthorized())
                .andExpect(jsonPath("$.code").value("UNAUTHENTICATED"));
        mockMvc.perform(get("/api/v1/me").header(MERCHANT_HEADER, UUID.randomUUID().toString()))
                .andExpect(status().isUnauthorized())
                .andExpect(jsonPath("$.code").value("UNAUTHENTICATED"));

        mockMvc.perform(get("/api/v1/me").header(CUSTOMER_HEADER, customerHeader))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.actorType").value("CUSTOMER"))
                .andExpect(jsonPath("$.id").value(customerHeader))
                .andExpect(jsonPath("$.merchantId").value(merchantHeader))
                .andExpect(jsonPath("$.displayName").value("测试客户"))
                .andExpect(jsonPath("$.locale").value("zh-CN"))
                .andExpect(jsonPath("$.timezone").value("Asia/Shanghai"))
                .andExpect(jsonPath("$.currency").value("CNY"));

        mockMvc.perform(get("/api/v1/me").header(MERCHANT_HEADER, merchantHeader))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.actorType").value("MERCHANT"))
                .andExpect(jsonPath("$.id").value(merchantHeader))
                .andExpect(jsonPath("$.merchantId").value(merchantHeader))
                .andExpect(jsonPath("$.displayName").value("主体商家"))
                .andExpect(jsonPath("$.timezone").value("Asia/Shanghai"))
                .andExpect(jsonPath("$.currency").value("CNY"));
    }

    @Test
    void consentDefaultsToFalseAndChangesWriteAnOutboxEvent() throws Exception {
        Merchant merchant = saveMerchant("同意商家");
        Customer customer = saveCustomer(merchant);
        String customerHeader = customer.getId().toString();
        String updateBody = """
                {"purpose":"proactive_outreach","channel":"in_app","granted":true}
                """;

        mockMvc.perform(get("/api/v1/me/consents").header(CUSTOMER_HEADER, customerHeader))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.purpose").value("proactive_outreach"))
                .andExpect(jsonPath("$.channel").value("in_app"))
                .andExpect(jsonPath("$.granted").value(false));
        assertThat(outboxEventRepository.count()).isZero();

        mockMvc.perform(put("/api/v1/me/consents")
                        .header(CUSTOMER_HEADER, customerHeader)
                        .contentType(MediaType.APPLICATION_JSON)
                        .content(updateBody))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.purpose").value("proactive_outreach"))
                .andExpect(jsonPath("$.channel").value("in_app"))
                .andExpect(jsonPath("$.granted").value(true))
                .andExpect(jsonPath("$.updatedAt").isString());

        Customer reloaded = customerRepository.findById(customer.getId()).orElseThrow();
        assertThat(reloaded.isProactiveOptIn()).isTrue();
        assertThat(reloaded.getProactiveOptInUpdatedAt()).isNotNull();
        assertThat(outboxEventRepository.count()).isEqualTo(1);
        OutboxEvent event = outboxEventRepository.findAll().get(0);
        assertThat(event.getEventType()).isEqualTo("customer.consent.updated");
        assertThat(event.getMerchantId()).isEqualTo(merchant.getId());
        assertThat(event.getCustomerId()).isEqualTo(customer.getId());
        assertThat(event.getStatus()).isEqualTo(OutboxStatus.PENDING);
        assertThat(event.getPayload())
                .containsEntry("purpose", "proactive_outreach")
                .containsEntry("channel", "in_app")
                .containsEntry("granted", true)
                .containsKey("updatedAt");

        mockMvc.perform(put("/api/v1/me/consents")
                        .header(CUSTOMER_HEADER, customerHeader)
                        .contentType(MediaType.APPLICATION_JSON)
                        .content(updateBody))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.granted").value(true));
        assertThat(outboxEventRepository.count()).isEqualTo(1);

        mockMvc.perform(put("/api/v1/me/consents")
                        .header(CUSTOMER_HEADER, customerHeader)
                        .contentType(MediaType.APPLICATION_JSON)
                        .content("""
                                {"purpose":"marketing","channel":"in_app","granted":true}
                                """))
                .andExpect(status().isBadRequest())
                .andExpect(jsonPath("$.code").value("VALIDATION_FAILED"));

        mockMvc.perform(put("/api/v1/me/consents")
                        .header(CUSTOMER_HEADER, customerHeader)
                        .contentType(MediaType.APPLICATION_JSON)
                        .content("""
                                {"purpose":"proactive_outreach","channel":"in_app"}
                                """))
                .andExpect(status().isBadRequest())
                .andExpect(jsonPath("$.code").value("VALIDATION_FAILED"));

        mockMvc.perform(put("/api/v1/me/consents")
                        .header(MERCHANT_HEADER, merchant.getId().toString())
                        .contentType(MediaType.APPLICATION_JSON)
                        .content(updateBody))
                .andExpect(status().isForbidden())
                .andExpect(jsonPath("$.code").value("FORBIDDEN"));

        mockMvc.perform(put("/api/v1/me/consents")
                        .contentType(MediaType.APPLICATION_JSON)
                        .content(updateBody))
                .andExpect(status().isUnauthorized())
                .andExpect(jsonPath("$.code").value("UNAUTHENTICATED"));
    }

    @Test
    void internalCustomerContextRequiresTokenAndMatchingCustomer() throws Exception {
        Merchant merchant = saveMerchant("上下文商家");
        Customer customer = saveCustomer(merchant);
        Customer other = saveCustomer(merchant);

        mockMvc.perform(get("/internal/v1/customers/{customerId}/context", customer.getId())
                        .header(CUSTOMER_HEADER, customer.getId().toString()))
                .andExpect(status().isUnauthorized())
                .andExpect(jsonPath("$.code").value("UNAUTHENTICATED"));

        mockMvc.perform(get("/internal/v1/customers/{customerId}/context", customer.getId())
                        .header(INTERNAL_TOKEN_HEADER, BACKEND_TOKEN))
                .andExpect(status().isUnauthorized())
                .andExpect(jsonPath("$.code").value("UNAUTHENTICATED"));

        mockMvc.perform(get("/internal/v1/customers/{customerId}/context", customer.getId())
                        .header(INTERNAL_TOKEN_HEADER, BACKEND_TOKEN)
                        .header(CUSTOMER_HEADER, customer.getId().toString()))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.customerId").value(customer.getId().toString()))
                .andExpect(jsonPath("$.merchantId").value(merchant.getId().toString()))
                .andExpect(jsonPath("$.displayName").value("测试客户"))
                .andExpect(jsonPath("$.locale").value("zh-CN"))
                .andExpect(jsonPath("$.timezone").value("Asia/Shanghai"))
                .andExpect(jsonPath("$.consent.purpose").value("proactive_outreach"))
                .andExpect(jsonPath("$.consent.channel").value("in_app"))
                .andExpect(jsonPath("$.consent.granted").value(false))
                .andExpect(jsonPath("$.memories").doesNotExist())
                .andExpect(jsonPath("$.memory").doesNotExist());

        mockMvc.perform(get("/internal/v1/customers/{customerId}/context", customer.getId())
                        .header(INTERNAL_TOKEN_HEADER, BACKEND_TOKEN)
                        .header(CUSTOMER_HEADER, other.getId().toString()))
                .andExpect(status().isForbidden())
                .andExpect(jsonPath("$.code").value("FORBIDDEN"));

        mockMvc.perform(get("/internal/v1/customers/{customerId}/context", customer.getId())
                        .header(INTERNAL_TOKEN_HEADER, BACKEND_TOKEN)
                        .header(MERCHANT_HEADER, merchant.getId().toString()))
                .andExpect(status().isForbidden())
                .andExpect(jsonPath("$.code").value("FORBIDDEN"));
    }

    @Test
    void behaviorEventsAreValidatedIdempotentAndDeliveredOnTheSameRow() throws Exception {
        Merchant merchant = saveMerchant("事件商家");
        Customer customer = saveCustomer(merchant);
        Product product = saveProduct(merchant, "事件商品");
        ProductVariant variant = saveVariant(product, "SKU-EVENT", 3);
        String customerHeader = customer.getId().toString();
        UUID eventId = UUID.randomUUID();
        String body = """
                {"eventId":"%s","eventType":"product_viewed","sessionId":"session-1",
                 "productId":"%s","variantId":"%s"}
                """.formatted(eventId, product.getId(), variant.getId());

        mockMvc.perform(post("/api/v1/events")
                        .header(CUSTOMER_HEADER, customerHeader)
                        .contentType(MediaType.APPLICATION_JSON)
                        .content(body))
                .andExpect(status().isAccepted())
                .andExpect(jsonPath("$.accepted").value(true))
                .andExpect(jsonPath("$.eventId").value(eventId.toString()));

        assertThat(outboxEventRepository.count()).isEqualTo(1);
        OutboxEvent stored = outboxEventRepository.findById(eventId).orElseThrow();
        assertThat(stored.getEventType()).isEqualTo("behavior.event.recorded");
        assertThat(stored.getMerchantId()).isEqualTo(merchant.getId());
        assertThat(stored.getCustomerId()).isEqualTo(customer.getId());
        assertThat(stored.getStatus()).isEqualTo(OutboxStatus.PENDING);
        assertThat(stored.getPayload())
                .containsEntry("sessionId", "session-1")
                .containsEntry("eventType", "product_viewed")
                .containsEntry("productId", product.getId().toString())
                .containsEntry("variantId", variant.getId().toString())
                .containsKey("occurredAt");

        mockMvc.perform(post("/api/v1/events")
                        .header(CUSTOMER_HEADER, customerHeader)
                        .contentType(MediaType.APPLICATION_JSON)
                        .content(body))
                .andExpect(status().isAccepted());
        assertThat(outboxEventRepository.count()).isEqualTo(1);

        assertThat(outboxPublisher.pollOnce()).isEqualTo(1);
        OutboxEvent delivered = outboxEventRepository.findById(eventId).orElseThrow();
        assertThat(delivered.getStatus()).isEqualTo(OutboxStatus.PUBLISHED);
        assertThat(delivered.getAttempts()).isEqualTo(1);
        assertThat(REQUESTS).hasSize(1);
        assertThat(REQUESTS.get(0).token()).isEqualTo(AGENT_TOKEN);
        assertThat(JsonPath.<String>read(REQUESTS.get(0).body(), "$.eventId"))
                .isEqualTo(eventId.toString());
        assertThat(JsonPath.<String>read(REQUESTS.get(0).body(), "$.type"))
                .isEqualTo("behavior.event.recorded");
        assertThat(JsonPath.<String>read(REQUESTS.get(0).body(), "$.data.eventType"))
                .isEqualTo("product_viewed");

        String invalidType = """
                {"eventId":"%s","eventType":"page_scrolled","sessionId":"s"}
                """.formatted(UUID.randomUUID());
        mockMvc.perform(post("/api/v1/events")
                        .header(CUSTOMER_HEADER, customerHeader)
                        .contentType(MediaType.APPLICATION_JSON)
                        .content(invalidType))
                .andExpect(status().isBadRequest())
                .andExpect(jsonPath("$.code").value("VALIDATION_FAILED"));

        String missingQuery = """
                {"eventId":"%s","eventType":"search_performed","sessionId":"s"}
                """.formatted(UUID.randomUUID());
        mockMvc.perform(post("/api/v1/events")
                        .header(CUSTOMER_HEADER, customerHeader)
                        .contentType(MediaType.APPLICATION_JSON)
                        .content(missingQuery))
                .andExpect(status().isBadRequest())
                .andExpect(jsonPath("$.code").value("VALIDATION_FAILED"));

        String unknownProperty = """
                {"eventId":"%s","eventType":"product_viewed","sessionId":"s",
                 "variantId":"%s","properties":{"nickname":"不应发送"}}
                """.formatted(UUID.randomUUID(), variant.getId());
        mockMvc.perform(post("/api/v1/events")
                        .header(CUSTOMER_HEADER, customerHeader)
                        .contentType(MediaType.APPLICATION_JSON)
                        .content(unknownProperty))
                .andExpect(status().isBadRequest())
                .andExpect(jsonPath("$.code").value("VALIDATION_FAILED"));

        String missingVariant = """
                {"eventId":"%s","eventType":"cart_item_added","sessionId":"s"}
                """.formatted(UUID.randomUUID());
        mockMvc.perform(post("/api/v1/events")
                        .header(CUSTOMER_HEADER, customerHeader)
                        .contentType(MediaType.APPLICATION_JSON)
                        .content(missingVariant))
                .andExpect(status().isBadRequest())
                .andExpect(jsonPath("$.code").value("VALIDATION_FAILED"));

        Merchant otherMerchant = saveMerchant("其他事件商家");
        Product otherProduct = saveProduct(otherMerchant, "其他商品");
        ProductVariant otherVariant = saveVariant(otherProduct, "SKU-OTHER", 2);
        String foreignVariant = """
                {"eventId":"%s","eventType":"product_viewed","sessionId":"s","variantId":"%s"}
                """.formatted(UUID.randomUUID(), otherVariant.getId());
        mockMvc.perform(post("/api/v1/events")
                        .header(CUSTOMER_HEADER, customerHeader)
                        .contentType(MediaType.APPLICATION_JSON)
                        .content(foreignVariant))
                .andExpect(status().isBadRequest())
                .andExpect(jsonPath("$.code").value("VALIDATION_FAILED"));

        mockMvc.perform(post("/api/v1/events")
                        .header(MERCHANT_HEADER, merchant.getId().toString())
                        .contentType(MediaType.APPLICATION_JSON)
                        .content(body))
                .andExpect(status().isForbidden())
                .andExpect(jsonPath("$.code").value("FORBIDDEN"));

        assertThat(outboxEventRepository.count()).isEqualTo(1);

        UUID searchId = UUID.randomUUID();
        String searchBody = """
                {"eventId":"%s","eventType":"search_performed","sessionId":"session-2",
                 "properties":{"query":"咖啡"}}
                """.formatted(searchId);
        mockMvc.perform(post("/api/v1/events")
                        .header(CUSTOMER_HEADER, customerHeader)
                        .contentType(MediaType.APPLICATION_JSON)
                        .content(searchBody))
                .andExpect(status().isAccepted());
        OutboxEvent searchEvent = outboxEventRepository.findById(searchId).orElseThrow();
        @SuppressWarnings("unchecked")
        Map<String, Object> properties = (Map<String, Object>) searchEvent.getPayload().get("properties");
        assertThat(properties).containsEntry("query", "咖啡");
    }

    @Test
    void outboxPublisherRetries5xxWithTheSameEventIdAndCorrectToken() throws Exception {
        Merchant merchant = saveMerchant("重试商家");
        Customer customer = saveCustomer(merchant);
        UUID eventId = appendEvent(merchant, customer, Map.of(
                "purpose", "proactive_outreach",
                "channel", "in_app",
                "granted", true));

        STUB_STATUS.set(503);
        assertThat(outboxPublisher.pollOnce()).isEqualTo(1);
        OutboxEvent failed = outboxEventRepository.findById(eventId).orElseThrow();
        assertThat(failed.getStatus()).isEqualTo(OutboxStatus.PENDING);
        assertThat(failed.getAttempts()).isEqualTo(1);
        assertThat(failed.getLastError()).contains("503");
        assertThat(failed.getAvailableAt()).isAfter(Instant.now());
        assertThat(outboxPublisher.pollOnce()).isZero();
        assertThat(REQUESTS).hasSize(1);
        assertThat(REQUESTS.get(0).token()).isEqualTo(AGENT_TOKEN);
        assertThat(JsonPath.<String>read(REQUESTS.get(0).body(), "$.eventId"))
                .isEqualTo(eventId.toString());
        assertThat(JsonPath.<String>read(REQUESTS.get(0).body(), "$.type"))
                .isEqualTo("customer.consent.updated");
        assertThat(JsonPath.<Integer>read(REQUESTS.get(0).body(), "$.schemaVersion")).isEqualTo(1);
        assertThat(JsonPath.<String>read(REQUESTS.get(0).body(), "$.subject.customerId"))
                .isEqualTo(customer.getId().toString());
        assertThat(JsonPath.<String>read(REQUESTS.get(0).body(), "$.subject.merchantId"))
                .isEqualTo(merchant.getId().toString());
        assertThat(JsonPath.<String>read(REQUESTS.get(0).body(), "$.data.channel")).isEqualTo("in_app");
        assertThat(JsonPath.<String>read(REQUESTS.get(0).body(), "$.traceId")).isNotBlank();

        makeEventDeliverable(eventId);
        STUB_STATUS.set(202);
        assertThat(outboxPublisher.pollOnce()).isEqualTo(1);
        OutboxEvent published = outboxEventRepository.findById(eventId).orElseThrow();
        assertThat(published.getStatus()).isEqualTo(OutboxStatus.PUBLISHED);
        assertThat(published.getAttempts()).isEqualTo(2);
        assertThat(published.getPublishedAt()).isNotNull();
        assertThat(published.getLastError()).isNull();
        assertThat(REQUESTS).hasSize(2);
        assertThat(JsonPath.<String>read(REQUESTS.get(1).body(), "$.eventId"))
                .isEqualTo(eventId.toString());
        assertThat(outboxEventRepository.count()).isEqualTo(1);
    }

    @Test
    void outboxPublisherRetriesTimeoutsAndMarksExhaustedEventsFailed() throws Exception {
        Merchant merchant = saveMerchant("超时商家");
        Customer customer = saveCustomer(merchant);
        UUID firstEventId = appendEvent(merchant, customer, Map.of("purpose", "proactive_outreach"));

        STUB_DELAY_MS.set(800);
        assertThat(outboxPublisher.pollOnce()).isEqualTo(1);
        OutboxEvent timedOut = outboxEventRepository.findById(firstEventId).orElseThrow();
        assertThat(timedOut.getStatus()).isEqualTo(OutboxStatus.PENDING);
        assertThat(timedOut.getAttempts()).isEqualTo(1);
        assertThat(timedOut.getLastError()).isNotBlank();
        assertThat(timedOut.getAvailableAt()).isAfter(Instant.now());
        assertThat(outboxPublisher.pollOnce()).isZero();
        assertThat(REQUESTS).hasSize(1);

        STUB_DELAY_MS.set(0);
        makeEventDeliverable(firstEventId);
        assertThat(outboxPublisher.pollOnce()).isEqualTo(1);
        OutboxEvent recovered = outboxEventRepository.findById(firstEventId).orElseThrow();
        assertThat(recovered.getStatus()).isEqualTo(OutboxStatus.PUBLISHED);
        assertThat(recovered.getAttempts()).isEqualTo(2);
        assertThat(REQUESTS).hasSize(2);
        assertThat(JsonPath.<String>read(REQUESTS.get(0).body(), "$.eventId"))
                .isEqualTo(firstEventId.toString());
        assertThat(JsonPath.<String>read(REQUESTS.get(1).body(), "$.eventId"))
                .isEqualTo(firstEventId.toString());

        UUID exhaustedEventId = appendEvent(merchant, customer, Map.of("purpose", "proactive_outreach"));
        STUB_STATUS.set(503);
        assertThat(outboxPublisher.pollOnce()).isEqualTo(1);
        OutboxEvent firstFailure = outboxEventRepository.findById(exhaustedEventId).orElseThrow();
        assertThat(firstFailure.getStatus()).isEqualTo(OutboxStatus.PENDING);
        assertThat(firstFailure.getAttempts()).isEqualTo(1);
        assertThat(firstFailure.getAvailableAt()).isAfter(Instant.now());
        assertThat(outboxPublisher.pollOnce()).isZero();
        makeEventDeliverable(exhaustedEventId);
        assertThat(outboxPublisher.pollOnce()).isEqualTo(1);
        OutboxEvent exhausted = outboxEventRepository.findById(exhaustedEventId).orElseThrow();
        assertThat(exhausted.getStatus()).isEqualTo(OutboxStatus.FAILED);
        assertThat(exhausted.getAttempts()).isEqualTo(2);
        assertThat(exhausted.getLastError()).contains("503");
        assertThat(REQUESTS).hasSize(4);

        assertThat(outboxPublisher.pollOnce()).isZero();
        assertThat(REQUESTS).hasSize(4);
        assertThat(outboxEventRepository.findById(exhaustedEventId).orElseThrow().getStatus())
                .isEqualTo(OutboxStatus.FAILED);
    }

    @Test
    void outboxAppendRollsBackWithTheCallerTransaction() {
        Merchant merchant = saveMerchant("事务商家");
        Customer customer = saveCustomer(merchant);
        TransactionTemplate transaction = new TransactionTemplate(transactionManager);

        transaction.executeWithoutResult(status -> {
            outboxService.append("customer.consent.updated", merchant.getId(), customer.getId(),
                    Map.of("purpose", "proactive_outreach"));
            status.setRollbackOnly();
        });
        assertThat(outboxEventRepository.count()).isZero();

        UUID committed = appendEvent(merchant, customer, Map.of("purpose", "proactive_outreach"));
        assertThat(outboxEventRepository.findById(committed)).isPresent();
    }

    @Test
    void interestsAreMerchantScopedServiceOnlyAndPaginate() throws Exception {
        Merchant merchantA = saveMerchant("兴趣商家 A");
        Merchant merchantB = saveMerchant("兴趣商家 B");
        Product productA = saveProduct(merchantA, "兴趣商品 A");
        ProductVariant variantA = saveVariant(productA, "SKU-INTEREST-A", 4);
        Product productB = saveProduct(merchantB, "兴趣商品 B");
        ProductVariant variantB = saveVariant(productB, "SKU-INTEREST-B", 4);
        Customer customerA1 = saveCustomer(merchantA);
        Customer customerA2 = saveCustomer(merchantA);
        Customer customerB = saveCustomer(merchantB);
        Instant since = Instant.now().minus(1, ChronoUnit.DAYS);

        postEvent(customerA1.getId(), """
                {"eventId":"%s","eventType":"product_viewed","sessionId":"s1","variantId":"%s"}
                """.formatted(UUID.randomUUID(), variantA.getId()));
        postEvent(customerA2.getId(), """
                {"eventId":"%s","eventType":"cart_item_added","sessionId":"s2",
                 "variantId":"%s","properties":{"quantity":2}}
                """.formatted(UUID.randomUUID(), variantA.getId()));
        postEvent(customerB.getId(), """
                {"eventId":"%s","eventType":"product_viewed","sessionId":"s3","variantId":"%s"}
                """.formatted(UUID.randomUUID(), variantB.getId()));

        MvcResult variantAResult = mockMvc.perform(get("/internal/v1/behavior/interests")
                        .header(INTERNAL_TOKEN_HEADER, BACKEND_TOKEN)
                        .param("variantId", variantA.getId().toString())
                        .param("since", since.toString()))
                .andExpect(status().isOk())
                .andReturn();
        String variantABody = responseBody(variantAResult);
        assertThat(readStrings(variantAResult, "$.items[*].customerId"))
                .containsExactlyInAnyOrder(customerA1.getId().toString(), customerA2.getId().toString());
        Map<String, Object> firstItem = JsonPath.read(variantABody, "$.items[0]");
        assertThat(firstItem.keySet()).containsExactlyInAnyOrder("customerId", "lastOccurredAt");
        assertThat(variantABody).doesNotContain("displayName", "email", "phone");

        MvcResult variantBResult = mockMvc.perform(get("/internal/v1/behavior/interests")
                        .header(INTERNAL_TOKEN_HEADER, BACKEND_TOKEN)
                        .param("variantId", variantB.getId().toString())
                        .param("since", since.toString()))
                .andExpect(status().isOk())
                .andReturn();
        assertThat(readStrings(variantBResult, "$.items[*].customerId"))
                .containsExactly(customerB.getId().toString());

        MvcResult firstPage = mockMvc.perform(get("/internal/v1/behavior/interests")
                        .header(INTERNAL_TOKEN_HEADER, BACKEND_TOKEN)
                        .param("variantId", variantA.getId().toString())
                        .param("since", since.toString())
                        .param("limit", "1"))
                .andExpect(status().isOk())
                .andReturn();
        List<String> firstPageIds = readStrings(firstPage, "$.items[*].customerId");
        String cursor = JsonPath.read(responseBody(firstPage), "$.nextCursor");
        assertThat(firstPageIds).hasSize(1);
        assertThat(cursor).isNotBlank();

        MvcResult secondPage = mockMvc.perform(get("/internal/v1/behavior/interests")
                        .header(INTERNAL_TOKEN_HEADER, BACKEND_TOKEN)
                        .param("variantId", variantA.getId().toString())
                        .param("since", since.toString())
                        .param("limit", "1")
                        .param("cursor", cursor))
                .andExpect(status().isOk())
                .andReturn();
        List<String> secondPageIds = readStrings(secondPage, "$.items[*].customerId");
        assertThat(secondPageIds).hasSize(1);
        assertThat(firstPageIds.get(0)).isNotEqualTo(secondPageIds.get(0));
        assertThat(List.of(firstPageIds.get(0), secondPageIds.get(0)))
                .containsExactlyInAnyOrder(customerA1.getId().toString(), customerA2.getId().toString());
        assertThat(JsonPath.<Object>read(responseBody(secondPage), "$.nextCursor")).isNull();

        mockMvc.perform(get("/internal/v1/behavior/interests")
                        .header(INTERNAL_TOKEN_HEADER, BACKEND_TOKEN)
                        .param("variantId", variantA.getId().toString())
                        .param("since", Instant.now().plus(1, ChronoUnit.DAYS).toString()))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.items.length()").value(0))
                .andExpect(jsonPath("$.nextCursor").value(org.hamcrest.Matchers.nullValue()));

        mockMvc.perform(get("/internal/v1/behavior/interests")
                        .param("variantId", variantA.getId().toString())
                        .param("since", since.toString()))
                .andExpect(status().isUnauthorized())
                .andExpect(jsonPath("$.code").value("UNAUTHENTICATED"));

        mockMvc.perform(get("/internal/v1/behavior/interests")
                        .header(INTERNAL_TOKEN_HEADER, BACKEND_TOKEN)
                        .param("variantId", variantA.getId().toString())
                        .param("since", "not-a-time"))
                .andExpect(status().isBadRequest())
                .andExpect(jsonPath("$.code").value("VALIDATION_FAILED"));
    }

    private Merchant saveMerchant(String name) {
        return merchantRepository.save(new Merchant(UUID.randomUUID(), name, "Asia/Shanghai", "CNY"));
    }

    private Customer saveCustomer(Merchant merchant) {
        return customerRepository.save(new Customer(UUID.randomUUID(), merchant, "测试客户"));
    }

    private Product saveProduct(Merchant merchant, String title) {
        return productRepository.save(new Product(
                UUID.randomUUID(), merchant, title, "测试分类", "", List.of(), Map.of(), ProductStatus.ACTIVE));
    }

    private ProductVariant saveVariant(Product product, String sku, int availableQty) {
        return variantRepository.save(new ProductVariant(
                UUID.randomUUID(),
                product,
                sku,
                "规格 " + sku,
                Map.of(),
                1000,
                "CNY",
                availableQty,
                0,
                VariantStatus.ACTIVE));
    }

    private UUID appendEvent(Merchant merchant, Customer customer, Map<String, Object> data) {
        return new TransactionTemplate(transactionManager).execute(status ->
                outboxService.append("customer.consent.updated", merchant.getId(), customer.getId(), data));
    }

    private void makeEventDeliverable(UUID eventId) {
        jdbcTemplate.update(
                "UPDATE events SET available_at = ? WHERE event_id = ?::uuid",
                Timestamp.from(Instant.now().minusSeconds(1)),
                eventId.toString());
    }

    private void postEvent(UUID customerId, String body) throws Exception {
        mockMvc.perform(post("/api/v1/events")
                        .header(CUSTOMER_HEADER, customerId.toString())
                        .contentType(MediaType.APPLICATION_JSON)
                        .content(body))
                .andExpect(status().isAccepted())
                .andExpect(jsonPath("$.accepted").value(true));
    }

    @SuppressWarnings("unchecked")
    private static List<String> readStrings(MvcResult result, String path) throws Exception {
        Object value = JsonPath.read(responseBody(result), path);
        return ((List<Object>) value).stream().map(String::valueOf).toList();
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

    private record CapturedRequest(String token, String body) {
    }
}
