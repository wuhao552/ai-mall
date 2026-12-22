package com.proactivecommerce.catalog;

import static org.assertj.core.api.Assertions.assertThat;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.content;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

import com.jayway.jsonpath.JsonPath;
import com.proactivecommerce.catalog.application.ProductAdminService;
import com.proactivecommerce.catalog.application.ProductMetadataResult;
import com.proactivecommerce.catalog.application.ProductMetadataUpdate;
import com.proactivecommerce.catalog.application.CatalogLookupService;
import com.proactivecommerce.catalog.application.VariantSnapshot;
import com.proactivecommerce.catalog.domain.Product;
import com.proactivecommerce.catalog.domain.ProductStatus;
import com.proactivecommerce.catalog.domain.ProductVariant;
import com.proactivecommerce.catalog.domain.VariantStatus;
import com.proactivecommerce.catalog.infrastructure.ProductRepository;
import com.proactivecommerce.catalog.infrastructure.ProductVariantRepository;
import com.proactivecommerce.common.api.ApiErrorCode;
import com.proactivecommerce.common.api.ApiException;
import com.proactivecommerce.common.api.CursorCodec;
import com.proactivecommerce.customer.domain.Customer;
import com.proactivecommerce.customer.infrastructure.CustomerRepository;
import com.proactivecommerce.inventory.application.InventoryAdjustmentResult;
import com.proactivecommerce.inventory.application.InventoryDeductionResult;
import com.proactivecommerce.inventory.application.InventoryService;
import com.proactivecommerce.inventory.application.PriceChangeResult;
import com.proactivecommerce.inventory.application.VariantAdminService;
import com.proactivecommerce.merchant.domain.Merchant;
import com.proactivecommerce.merchant.infrastructure.MerchantRepository;
import java.nio.charset.StandardCharsets;
import java.sql.Connection;
import java.sql.DriverManager;
import java.sql.SQLException;
import java.sql.Statement;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import java.util.UUID;
import java.util.concurrent.Callable;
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
 * T-06 catalog/inventory integration tests against a real PostgreSQL schema.
 *
 * <p>Run with {@code ./mvnw verify -Ppostgres-it} after exporting the
 * COMMERCE_TEST_DATABASE_* variables and INTERNAL_BACKEND_TOKEN. The test class
 * creates its own random schema in the configured test database and drops it
 * afterwards; it never touches the business schema.
 */
@SpringBootTest
@AutoConfigureMockMvc
@ActiveProfiles("local")
class CatalogInventoryIT {

    private static final String CUSTOMER_HEADER = "X-Demo-Customer-Id";
    private static final String MERCHANT_HEADER = "X-Demo-Merchant-Id";
    private static final String INTERNAL_TOKEN_HEADER = "X-Internal-Token";

    private static final String BASE_URL = requireEnv("COMMERCE_TEST_DATABASE_URL");
    private static final String USERNAME = requireEnv("COMMERCE_TEST_DATABASE_USERNAME");
    private static final String PASSWORD = requireEnv("COMMERCE_TEST_DATABASE_PASSWORD");
    private static final String INTERNAL_TOKEN = requireEnv("INTERNAL_BACKEND_TOKEN");
    private static final String EXPECTED_DATABASE = databaseName(BASE_URL);
    private static final String SCHEMA = "it_" + UUID.randomUUID().toString().replace("-", "").substring(0, 12);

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
    }

    @DynamicPropertySource
    static void testDatabaseProperties(DynamicPropertyRegistry registry) {
        registry.add("spring.datasource.url", CatalogInventoryIT::jdbcUrlWithSchema);
        registry.add("spring.datasource.username", () -> USERNAME);
        registry.add("spring.datasource.password", () -> PASSWORD);
        registry.add("spring.flyway.schemas", () -> SCHEMA);
        registry.add("spring.flyway.default-schema", () -> SCHEMA);
        registry.add("spring.flyway.create-schemas", () -> "false");
        registry.add("spring.jpa.properties.hibernate.default_schema", () -> SCHEMA);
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
    private InventoryService inventoryService;

    @Autowired
    private VariantAdminService variantAdminService;

    @Autowired
    private ProductAdminService productAdminService;

    @Autowired
    private CatalogLookupService catalogLookupService;

    @AfterAll
    static void dropTestSchema() {
        try (Connection connection = DriverManager.getConnection(BASE_URL, USERNAME, PASSWORD);
                Statement statement = connection.createStatement()) {
            statement.execute("DROP SCHEMA IF EXISTS " + SCHEMA + " CASCADE");
        } catch (SQLException ex) {
            throw new IllegalStateException("Failed to drop integration test schema " + SCHEMA, ex);
        }
    }

    @BeforeEach
    void resetDatabase() {
        assertThat(jdbcTemplate.queryForObject("SELECT current_database()", String.class))
                .isEqualTo(EXPECTED_DATABASE);
        assertThat(jdbcTemplate.queryForObject("SELECT current_schema()", String.class))
                .isEqualTo(SCHEMA);
        jdbcTemplate.execute("TRUNCATE TABLE merchants CASCADE");
    }

    @Test
    void consumerListingHidesUnsellableProductsAndPagesWithoutDuplicates() throws Exception {
        Merchant merchant = saveMerchant("主商家");
        Product coffee = saveProduct(merchant, "精品咖啡机", "咖啡", "可制作拿铁", ProductStatus.ACTIVE,
                List.of(image("products/test.webp", "测试咖啡机", 800, 600)),
                Map.of("brand", "拾光"));
        ProductVariant coffeeA = saveVariant(coffee, "SKU-COFFEE-A", 1000, 3, 0, VariantStatus.ACTIVE);
        saveVariant(coffee, "SKU-COFFEE-B", 1500, 2, 0, VariantStatus.ACTIVE);
        saveVariant(coffee, "SKU-COFFEE-C", 9999, 2, 0, VariantStatus.INACTIVE);

        Product lamp = saveProduct(merchant, "落地灯", "家居", "卧室照明", ProductStatus.ACTIVE,
                List.of(), Map.of());
        saveVariant(lamp, "SKU-LAMP-A", 2500, 5, 0, VariantStatus.ACTIVE);

        Product outOfStock = saveProduct(merchant, "缺货咖啡机", "咖啡", "", ProductStatus.ACTIVE,
                List.of(), Map.of());
        saveVariant(outOfStock, "SKU-NOSTOCK", 3000, 0, 0, VariantStatus.ACTIVE);

        Product draft = saveProduct(merchant, "草稿咖啡", "咖啡", "", ProductStatus.DRAFT,
                List.of(), Map.of());
        saveVariant(draft, "SKU-DRAFT", 3000, 5, 0, VariantStatus.ACTIVE);

        Product archived = saveProduct(merchant, "归档咖啡", "咖啡", "", ProductStatus.ARCHIVED,
                List.of(), Map.of());
        saveVariant(archived, "SKU-ARCHIVED", 3000, 5, 0, VariantStatus.ACTIVE);

        Product inactiveOnly = saveProduct(merchant, "停售咖啡机", "咖啡", "", ProductStatus.ACTIVE,
                List.of(), Map.of());
        saveVariant(inactiveOnly, "SKU-INACTIVE", 3000, 5, 0, VariantStatus.INACTIVE);

        String customer = saveCustomer(merchant).getId().toString();
        List<String> seen = new ArrayList<>();
        String cursor = null;
        boolean exhausted = false;
        for (int attempt = 0; attempt < 5; attempt++) {
            MockHttpServletRequestBuilder request = get("/api/v1/catalog/products")
                    .header(CUSTOMER_HEADER, customer)
                    .param("limit", "1");
            if (cursor != null) {
                request.param("cursor", cursor);
            }
            MvcResult result = mockMvc.perform(request)
                    .andExpect(status().isOk())
                    .andExpect(content().contentTypeCompatibleWith(MediaType.APPLICATION_JSON))
                    .andReturn();
            seen.addAll(readStrings(result, "$.items[*].id"));
            cursor = readCursor(result);
            if (cursor == null) {
                exhausted = true;
                break;
            }
        }
        assertThat(exhausted).isTrue();
        assertThat(seen).containsExactlyInAnyOrder(coffee.getId().toString(), lamp.getId().toString());

        mockMvc.perform(get("/api/v1/catalog/products")
                        .header(CUSTOMER_HEADER, customer)
                        .param("q", "拿铁"))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.items.length()").value(1))
                .andExpect(jsonPath("$.items[0].id").value(coffee.getId().toString()))
                .andExpect(jsonPath("$.items[0].minPriceMinor").value(1000))
                .andExpect(jsonPath("$.items[0].maxPriceMinor").value(1500))
                .andExpect(jsonPath("$.items[0].currency").value("CNY"))
                .andExpect(jsonPath("$.items[0].images[0].url").value("/media/products/test.webp"))
                .andExpect(jsonPath("$.items[0].images[0].alt").value("测试咖啡机"));

        mockMvc.perform(get("/api/v1/catalog/products")
                        .header(CUSTOMER_HEADER, customer)
                        .param("category", "咖啡"))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.items.length()").value(1))
                .andExpect(jsonPath("$.items[0].id").value(coffee.getId().toString()));

        MvcResult noMatches = mockMvc.perform(get("/api/v1/catalog/products")
                        .header(CUSTOMER_HEADER, customer)
                        .param("q", "不存在的商品"))
                .andExpect(status().isOk())
                .andReturn();
        assertThat(readStrings(noMatches, "$.items[*].id")).isEmpty();
        assertThat(readCursor(noMatches)).isNull();

        mockMvc.perform(get("/api/v1/catalog/products")
                        .header(CUSTOMER_HEADER, customer)
                        .param("limit", "0"))
                .andExpect(status().isBadRequest())
                .andExpect(jsonPath("$.code").value("VALIDATION_FAILED"));

        mockMvc.perform(get("/api/v1/catalog/products")
                        .header(CUSTOMER_HEADER, customer)
                        .param("cursor", CursorCodec.encode("not-a-uuid")))
                .andExpect(status().isBadRequest())
                .andExpect(jsonPath("$.code").value("VALIDATION_FAILED"));

        assertThat(coffeeA.getSku()).isNotBlank();
    }

    @Test
    void consumerDetailMapsImagesVariantsAndStoreAndHidesNonSellableProducts() throws Exception {
        Merchant merchant = saveMerchant("详情商家");
        Product product = saveProduct(merchant, "详情咖啡机", "厨房电器", "描述", ProductStatus.ACTIVE,
                List.of(image("products/detail.webp", "详情图", 640, 480)),
                Map.of("brand", "拾光", "pressureBar", 15));
        ProductVariant unavailable = saveVariant(product, "SKU-DETAIL-A", 1000, 0, 2, VariantStatus.ACTIVE);
        ProductVariant available = saveVariant(product, "SKU-DETAIL-B", 2000, 4, 2, VariantStatus.ACTIVE);
        saveVariant(product, "SKU-DETAIL-C", 3000, 4, 2, VariantStatus.INACTIVE);
        String customer = saveCustomer(merchant).getId().toString();

        mockMvc.perform(get("/api/v1/catalog/products/{productId}", product.getId())
                        .header(CUSTOMER_HEADER, customer))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.id").value(product.getId().toString()))
                .andExpect(jsonPath("$.merchantId").value(merchant.getId().toString()))
                .andExpect(jsonPath("$.title").value("详情咖啡机"))
                .andExpect(jsonPath("$.category").value("厨房电器"))
                .andExpect(jsonPath("$.description").value("描述"))
                .andExpect(jsonPath("$.attributes.brand").value("拾光"))
                .andExpect(jsonPath("$.attributes.pressureBar").value(15))
                .andExpect(jsonPath("$.images[0].url").value("/media/products/detail.webp"))
                .andExpect(jsonPath("$.images[0].alt").value("详情图"))
                .andExpect(jsonPath("$.images[0].width").value(640))
                .andExpect(jsonPath("$.images[0].height").value(480))
                .andExpect(jsonPath("$.variants.length()").value(2))
                .andExpect(jsonPath("$.variants[0].id").value(unavailable.getId().toString()))
                .andExpect(jsonPath("$.variants[0].sku").value("SKU-DETAIL-A"))
                .andExpect(jsonPath("$.variants[0].available").value(false))
                .andExpect(jsonPath("$.variants[1].id").value(available.getId().toString()))
                .andExpect(jsonPath("$.variants[1].available").value(true))
                .andExpect(jsonPath("$.variants[1].priceMinor").value(2000))
                .andExpect(jsonPath("$.store.id").value(merchant.getId().toString()))
                .andExpect(jsonPath("$.store.name").value("详情商家"))
                .andExpect(jsonPath("$.store.timezone").value("Asia/Shanghai"))
                .andExpect(jsonPath("$.store.currency").value("CNY"))
                .andExpect(jsonPath("$.imageUrl").doesNotExist());

        Product unsellable = saveProduct(merchant, "无货商品", "厨房电器", "", ProductStatus.ACTIVE,
                List.of(), Map.of());
        saveVariant(unsellable, "SKU-UNSELLABLE", 1000, 0, 0, VariantStatus.ACTIVE);
        mockMvc.perform(get("/api/v1/catalog/products/{productId}", unsellable.getId())
                        .header(CUSTOMER_HEADER, customer))
                .andExpect(status().isNotFound())
                .andExpect(content().contentTypeCompatibleWith(MediaType.APPLICATION_PROBLEM_JSON))
                .andExpect(jsonPath("$.code").value("NOT_FOUND"));

        mockMvc.perform(get("/api/v1/catalog/products/{productId}", UUID.randomUUID())
                        .header(CUSTOMER_HEADER, customer))
                .andExpect(status().isNotFound())
                .andExpect(jsonPath("$.code").value("NOT_FOUND"));

        mockMvc.perform(get("/api/v1/catalog/products/{productId}", product.getId())
                        .header(MERCHANT_HEADER, merchant.getId().toString()))
                .andExpect(status().isForbidden())
                .andExpect(jsonPath("$.code").value("FORBIDDEN"));
    }

    @Test
    void categoriesAreDistinctAndOnlyCoverSellableProducts() throws Exception {
        Merchant merchant = saveMerchant("类目商家");
        Product coffeeOne = saveProduct(merchant, "咖啡一", "咖啡", "", ProductStatus.ACTIVE,
                List.of(), Map.of());
        saveVariant(coffeeOne, "SKU-CAT-COFFEE-1", 1000, 2, 0, VariantStatus.ACTIVE);
        Product coffeeTwo = saveProduct(merchant, "咖啡二", "咖啡", "", ProductStatus.ACTIVE,
                List.of(), Map.of());
        saveVariant(coffeeTwo, "SKU-CAT-COFFEE-2", 1000, 2, 0, VariantStatus.ACTIVE);
        Product home = saveProduct(merchant, "家居", "家居", "", ProductStatus.ACTIVE,
                List.of(), Map.of());
        saveVariant(home, "SKU-CAT-HOME", 1000, 2, 0, VariantStatus.ACTIVE);
        Product hidden = saveProduct(merchant, "草稿", "隐藏类目", "", ProductStatus.DRAFT,
                List.of(), Map.of());
        saveVariant(hidden, "SKU-CAT-HIDDEN", 1000, 2, 0, VariantStatus.ACTIVE);
        Product empty = saveProduct(merchant, "空库存", "空类目", "", ProductStatus.ACTIVE,
                List.of(), Map.of());
        saveVariant(empty, "SKU-CAT-EMPTY", 1000, 0, 0, VariantStatus.ACTIVE);

        String customer = saveCustomer(merchant).getId().toString();
        MvcResult result = mockMvc.perform(get("/api/v1/catalog/categories")
                        .header(CUSTOMER_HEADER, customer))
                .andExpect(status().isOk())
                .andReturn();

        assertThat(readStrings(result, "$[*]")).containsExactlyInAnyOrder("咖啡", "家居");
    }

    @Test
    void merchantCatalogAndInventoryAreScopedAndIncludeNonSellableProducts() throws Exception {
        Merchant merchantA = saveMerchant("商家 A");
        Merchant merchantB = saveMerchant("商家 B");
        Product activeA = saveProduct(merchantA, "A 在售", "家居", "", ProductStatus.ACTIVE,
                List.of(), Map.of());
        ProductVariant activeVariantA = saveVariant(activeA, "SKU-A-1", 1000, 4, 2, VariantStatus.ACTIVE);
        ProductVariant inactiveVariantA = saveVariant(activeA, "SKU-A-2", 1200, 9, 1, VariantStatus.INACTIVE);
        Product draftA = saveProduct(merchantA, "A 草稿", "家居", "", ProductStatus.DRAFT,
                List.of(), Map.of());
        saveVariant(draftA, "SKU-A-3", 1300, 1, 0, VariantStatus.ACTIVE);
        Product activeB = saveProduct(merchantB, "B 在售", "家居", "", ProductStatus.ACTIVE,
                List.of(), Map.of());
        ProductVariant activeVariantB = saveVariant(activeB, "SKU-B-1", 1400, 5, 1, VariantStatus.ACTIVE);
        String customerAHeader = saveCustomer(merchantA).getId().toString();

        String merchantHeader = merchantA.getId().toString();
        MvcResult listResult = mockMvc.perform(get("/api/v1/merchant/catalog/products")
                        .header(MERCHANT_HEADER, merchantHeader)
                        .param("limit", "50"))
                .andExpect(status().isOk())
                .andReturn();
        assertThat(readStrings(listResult, "$.items[*].id"))
                .containsExactlyInAnyOrder(activeA.getId().toString(), draftA.getId().toString());

        MvcResult filtered = mockMvc.perform(get("/api/v1/merchant/catalog/products")
                        .header(MERCHANT_HEADER, merchantHeader)
                        .param("status", "DRAFT"))
                .andExpect(status().isOk())
                .andReturn();
        assertThat(readStrings(filtered, "$.items[*].id"))
                .containsExactly(draftA.getId().toString());

        mockMvc.perform(get("/api/v1/merchant/catalog/products/{productId}", activeA.getId())
                        .header(MERCHANT_HEADER, merchantHeader))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.status").value("ACTIVE"))
                .andExpect(jsonPath("$.version").value(1))
                .andExpect(jsonPath("$.createdAt").isString())
                .andExpect(jsonPath("$.updatedAt").isString())
                .andExpect(jsonPath("$.variants.length()").value(2))
                .andExpect(jsonPath("$.variants[0].id").value(activeVariantA.getId().toString()))
                .andExpect(jsonPath("$.variants[0].availableQty").value(4))
                .andExpect(jsonPath("$.variants[0].safetyStock").value(2))
                .andExpect(jsonPath("$.variants[0].status").value("ACTIVE"))
                .andExpect(jsonPath("$.variants[1].id").value(inactiveVariantA.getId().toString()))
                .andExpect(jsonPath("$.variants[1].status").value("INACTIVE"));

        mockMvc.perform(get("/api/v1/merchant/catalog/products/{productId}", activeA.getId())
                        .header(MERCHANT_HEADER, merchantB.getId().toString()))
                .andExpect(status().isNotFound())
                .andExpect(jsonPath("$.code").value("NOT_FOUND"));

        mockMvc.perform(get("/api/v1/merchant/catalog/products")
                        .header(MERCHANT_HEADER, merchantHeader)
                        .param("status", "BOGUS"))
                .andExpect(status().isBadRequest())
                .andExpect(jsonPath("$.code").value("VALIDATION_FAILED"));

        MvcResult inventory = mockMvc.perform(get("/api/v1/merchant/inventory")
                        .header(MERCHANT_HEADER, merchantHeader)
                        .param("limit", "50"))
                .andExpect(status().isOk())
                .andReturn();
        List<String> variantIds = readStrings(inventory, "$.items[*].variantId");
        assertThat(variantIds).contains(
                activeVariantA.getId().toString(),
                inactiveVariantA.getId().toString());
        assertThat(variantIds).hasSize(3);
        assertThat(variantIds).doesNotContain(activeVariantB.getId().toString());

        mockMvc.perform(get("/api/v1/merchant/catalog/products"))
                .andExpect(status().isUnauthorized())
                .andExpect(jsonPath("$.code").value("UNAUTHENTICATED"));
        mockMvc.perform(get("/api/v1/merchant/catalog/products")
                        .header(CUSTOMER_HEADER, customerAHeader)
                        .header(MERCHANT_HEADER, merchantHeader))
                .andExpect(status().isBadRequest())
                .andExpect(jsonPath("$.code").value("VALIDATION_FAILED"));
        mockMvc.perform(get("/api/v1/merchant/catalog/products")
                        .header(CUSTOMER_HEADER, customerAHeader))
                .andExpect(status().isForbidden())
                .andExpect(jsonPath("$.code").value("FORBIDDEN"));
    }

    @Test
    void internalCatalogAndInventoryRequireServiceTokenAndMatchingActorScope() throws Exception {
        Merchant merchantA = saveMerchant("内部商家 A");
        Merchant merchantB = saveMerchant("内部商家 B");
        Product productA = saveProduct(merchantA, "内部商品 A", "家居", "", ProductStatus.ACTIVE,
                List.of(), Map.of());
        ProductVariant variantA = saveVariant(productA, "SKU-INTERNAL-A", 1000, 4, 2, VariantStatus.ACTIVE);
        saveProduct(merchantB, "内部商品 B", "家居", "", ProductStatus.ACTIVE, List.of(), Map.of());
        String customer = saveCustomer(merchantA).getId().toString();

        mockMvc.perform(get("/internal/v1/catalog/products")
                        .header(CUSTOMER_HEADER, customer))
                .andExpect(status().isUnauthorized())
                .andExpect(jsonPath("$.code").value("UNAUTHENTICATED"));

        mockMvc.perform(get("/internal/v1/catalog/products")
                        .header(INTERNAL_TOKEN_HEADER, INTERNAL_TOKEN))
                .andExpect(status().isUnauthorized())
                .andExpect(jsonPath("$.code").value("UNAUTHENTICATED"));

        mockMvc.perform(get("/internal/v1/catalog/products")
                        .header(INTERNAL_TOKEN_HEADER, "wrong-internal-token")
                        .header(CUSTOMER_HEADER, customer))
                .andExpect(status().isUnauthorized())
                .andExpect(jsonPath("$.code").value("UNAUTHENTICATED"));

        MvcResult internalCatalog = mockMvc.perform(get("/internal/v1/catalog/products")
                        .header(INTERNAL_TOKEN_HEADER, INTERNAL_TOKEN)
                        .header(CUSTOMER_HEADER, customer))
                .andExpect(status().isOk())
                .andReturn();
        assertThat(readStrings(internalCatalog, "$.items[*].id"))
                .containsExactly(productA.getId().toString());

        mockMvc.perform(get("/internal/v1/catalog/products")
                        .header(INTERNAL_TOKEN_HEADER, INTERNAL_TOKEN)
                        .header(MERCHANT_HEADER, merchantA.getId().toString()))
                .andExpect(status().isForbidden())
                .andExpect(jsonPath("$.code").value("FORBIDDEN"));

        mockMvc.perform(get("/internal/v1/merchants/{merchantId}/catalog/products",
                        merchantA.getId())
                        .header(INTERNAL_TOKEN_HEADER, INTERNAL_TOKEN)
                        .header(MERCHANT_HEADER, merchantA.getId().toString()))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.items.length()").value(1))
                .andExpect(jsonPath("$.items[0].id").value(productA.getId().toString()));

        mockMvc.perform(get("/internal/v1/merchants/{merchantId}/catalog/products",
                        merchantA.getId())
                        .header(INTERNAL_TOKEN_HEADER, INTERNAL_TOKEN)
                        .header(MERCHANT_HEADER, merchantB.getId().toString()))
                .andExpect(status().isForbidden())
                .andExpect(jsonPath("$.code").value("FORBIDDEN"));

        mockMvc.perform(get("/internal/v1/merchants/{merchantId}/catalog/products",
                        merchantA.getId())
                        .header(INTERNAL_TOKEN_HEADER, INTERNAL_TOKEN)
                        .header(CUSTOMER_HEADER, customer))
                .andExpect(status().isForbidden())
                .andExpect(jsonPath("$.code").value("FORBIDDEN"));

        mockMvc.perform(get("/internal/v1/merchants/{merchantId}/catalog/products/{productId}",
                        merchantA.getId(), productA.getId())
                        .header(INTERNAL_TOKEN_HEADER, INTERNAL_TOKEN)
                        .header(MERCHANT_HEADER, merchantA.getId().toString()))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.id").value(productA.getId().toString()));

        mockMvc.perform(get("/internal/v1/merchants/{merchantId}/inventory", merchantA.getId())
                        .header(INTERNAL_TOKEN_HEADER, INTERNAL_TOKEN)
                        .header(MERCHANT_HEADER, merchantA.getId().toString()))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.items.length()").value(1))
                .andExpect(jsonPath("$.items[0].variantId").value(variantA.getId().toString()));

        mockMvc.perform(get("/internal/v1/merchants/{merchantId}/inventory", merchantA.getId())
                        .header(INTERNAL_TOKEN_HEADER, INTERNAL_TOKEN)
                        .header(MERCHANT_HEADER, merchantB.getId().toString()))
                .andExpect(status().isForbidden())
                .andExpect(jsonPath("$.code").value("FORBIDDEN"));
    }

    @Test
    void concurrentDeductionOfLastUnitHasOneWinner() throws Exception {
        Merchant merchant = saveMerchant("并发商家");
        Product product = saveProduct(merchant, "最后一件", "家居", "", ProductStatus.ACTIVE,
                List.of(), Map.of());
        ProductVariant variant = saveVariant(product, "SKU-LAST-ONE", 1000, 1, 0, VariantStatus.ACTIVE);

        ExecutorService executor = Executors.newFixedThreadPool(2);
        CountDownLatch ready = new CountDownLatch(2);
        CountDownLatch start = new CountDownLatch(1);
        Callable<Object> attempt = () -> {
            ready.countDown();
            if (!start.await(5, TimeUnit.SECONDS)) {
                throw new IllegalStateException("start latch timed out");
            }
            try {
                return inventoryService.deduct(merchant.getId(), variant.getId(), 1);
            } catch (ApiException ex) {
                return ex;
            }
        };
        try {
            Future<Object> first = executor.submit(attempt);
            Future<Object> second = executor.submit(attempt);
            assertThat(ready.await(5, TimeUnit.SECONDS)).isTrue();
            start.countDown();

            List<Object> outcomes = List.of(
                    first.get(15, TimeUnit.SECONDS),
                    second.get(15, TimeUnit.SECONDS));
            List<InventoryDeductionResult> successes = outcomes.stream()
                    .filter(InventoryDeductionResult.class::isInstance)
                    .map(InventoryDeductionResult.class::cast)
                    .toList();
            List<ApiException> failures = outcomes.stream()
                    .filter(ApiException.class::isInstance)
                    .map(ApiException.class::cast)
                    .toList();

            assertThat(successes).hasSize(1);
            assertThat(failures).hasSize(1);
            assertThat(failures.get(0).getCode()).isEqualTo(ApiErrorCode.CONFLICT);
            InventoryDeductionResult result = successes.get(0);
            assertThat(result.previousAvailableQty()).isEqualTo(1);
            assertThat(result.availableQty()).isZero();
            assertThat(result.thresholdCrossed()).isTrue();
        } finally {
            executor.shutdownNow();
        }

        ProductVariant reloaded = variantRepository.findById(variant.getId()).orElseThrow();
        assertThat(reloaded.getAvailableQty()).isZero();
    }

    @Test
    void adminUpdatesEnforceVersionOwnershipAndIncrementVersions() {
        Merchant merchant = saveMerchant("更新商家");
        Product product = saveProduct(merchant, "旧标题", "旧分类", "旧描述", ProductStatus.ACTIVE,
                List.of(), Map.of());
        ProductVariant variant = saveVariant(product, "SKU-ADMIN", 1000, 5, 0, VariantStatus.ACTIVE);
        UUID merchantId = merchant.getId();
        UUID productId = product.getId();
        UUID variantId = variant.getId();

        ProductMetadataResult productResult = productAdminService.updateProduct(
                merchantId,
                productId,
                1,
                new ProductMetadataUpdate("新标题", null, "新分类", Map.of("color", "黑"), null));
        assertThat(productResult.previousVersion()).isEqualTo(1);
        assertThat(productResult.version()).isEqualTo(2);
        assertThat(productResult.title()).isEqualTo("新标题");
        assertThat(productResult.category()).isEqualTo("新分类");
        assertThat(productResult.attributes()).containsEntry("color", "黑");
        Product reloadedProduct = productRepository.findById(productId).orElseThrow();
        assertThat(reloadedProduct.getVersion()).isEqualTo(2);
        assertThat(reloadedProduct.getTitle()).isEqualTo("新标题");

        ApiException staleProduct = assertThrows(ApiException.class,
                () -> productAdminService.updateProduct(merchantId, productId, 1,
                        new ProductMetadataUpdate("过期标题", null, null, null, null)));
        assertThat(staleProduct.getCode()).isEqualTo(ApiErrorCode.STALE_TARGET_VERSION);

        ApiException foreignProduct = assertThrows(ApiException.class,
                () -> productAdminService.updateProduct(UUID.randomUUID(), productId, 2,
                        new ProductMetadataUpdate("越权标题", null, null, null, null)));
        assertThat(foreignProduct.getCode()).isEqualTo(ApiErrorCode.NOT_FOUND);

        PriceChangeResult priceResult = variantAdminService.updatePrice(
                merchantId, variantId, 1, 2000, "CNY");
        assertThat(priceResult.previousPriceMinor()).isEqualTo(1000);
        assertThat(priceResult.priceMinor()).isEqualTo(2000);
        assertThat(priceResult.previousVersion()).isEqualTo(1);
        assertThat(priceResult.version()).isEqualTo(2);
        assertThat(priceResult.productId()).isEqualTo(productId);

        ApiException stalePrice = assertThrows(ApiException.class,
                () -> variantAdminService.updatePrice(merchantId, variantId, 1, 2100, "CNY"));
        assertThat(stalePrice.getCode()).isEqualTo(ApiErrorCode.STALE_TARGET_VERSION);

        ApiException foreignPrice = assertThrows(ApiException.class,
                () -> variantAdminService.updatePrice(UUID.randomUUID(), variantId, 2, 2100, "CNY"));
        assertThat(foreignPrice.getCode()).isEqualTo(ApiErrorCode.NOT_FOUND);

        InventoryAdjustmentResult adjustment = inventoryService.adjust(
                merchantId, variantId, 2, 7, 3);
        assertThat(adjustment.previousAvailableQty()).isEqualTo(5);
        assertThat(adjustment.availableQty()).isEqualTo(7);
        assertThat(adjustment.previousSafetyStock()).isZero();
        assertThat(adjustment.safetyStock()).isEqualTo(3);
        assertThat(adjustment.previousVersion()).isEqualTo(2);
        assertThat(adjustment.version()).isEqualTo(3);

        ApiException staleInventory = assertThrows(ApiException.class,
                () -> inventoryService.adjust(merchantId, variantId, 2, 8, 3));
        assertThat(staleInventory.getCode()).isEqualTo(ApiErrorCode.STALE_TARGET_VERSION);

        ApiException negativeInventory = assertThrows(ApiException.class,
                () -> inventoryService.adjust(merchantId, variantId, 3, -1, null));
        assertThat(negativeInventory.getCode()).isEqualTo(ApiErrorCode.VALIDATION_FAILED);

        ProductVariant reloadedVariant = variantRepository.findById(variantId).orElseThrow();
        assertThat(reloadedVariant.getPriceMinor()).isEqualTo(2000);
        assertThat(reloadedVariant.getAvailableQty()).isEqualTo(7);
        assertThat(reloadedVariant.getSafetyStock()).isEqualTo(3);
        assertThat(reloadedVariant.getVersion()).isEqualTo(3);
    }

    @Test
    void lookupServiceReturnsVariantSnapshotForCartAndOrderSnapshots() {
        Merchant merchant = saveMerchant("快照商家");
        Product product = saveProduct(merchant, "快照商品", "家居", "描述", ProductStatus.ACTIVE,
                List.of(image("products/snapshot.webp", "快照图", 100, 100)),
                Map.of("brand", "拾光"));
        ProductVariant variant = saveVariant(product, "SKU-SNAPSHOT", 1599, 6, 2, VariantStatus.ACTIVE);

        VariantSnapshot snapshot = catalogLookupService.getVariant(variant.getId());

        assertThat(snapshot.variantId()).isEqualTo(variant.getId());
        assertThat(snapshot.productId()).isEqualTo(product.getId());
        assertThat(snapshot.merchantId()).isEqualTo(merchant.getId());
        assertThat(snapshot.sku()).isEqualTo("SKU-SNAPSHOT");
        assertThat(snapshot.productTitle()).isEqualTo("快照商品");
        assertThat(snapshot.imageKey()).isEqualTo("products/snapshot.webp");
        assertThat(snapshot.priceMinor()).isEqualTo(1599);
        assertThat(snapshot.availableQty()).isEqualTo(6);
        assertThat(snapshot.productStatus()).isEqualTo(ProductStatus.ACTIVE);
        assertThat(snapshot.variantStatus()).isEqualTo(VariantStatus.ACTIVE);
        assertThat(catalogLookupService.getVariants(List.of(variant.getId()))).hasSize(1);

        ApiException missing = assertThrows(ApiException.class,
                () -> catalogLookupService.getVariant(UUID.randomUUID()));
        assertThat(missing.getCode()).isEqualTo(ApiErrorCode.NOT_FOUND);
    }

    private Merchant saveMerchant(String name) {
        return merchantRepository.save(new Merchant(UUID.randomUUID(), name, "Asia/Shanghai", "CNY"));
    }

    private Customer saveCustomer(Merchant merchant) {
        return customerRepository.save(new Customer(UUID.randomUUID(), merchant, "测试客户"));
    }

    private Product saveProduct(Merchant merchant, String title, String category, String description,
            ProductStatus status, List<Map<String, Object>> images, Map<String, Object> attributes) {
        return productRepository.save(new Product(
                UUID.randomUUID(), merchant, title, category, description, images, attributes, status));
    }

    private ProductVariant saveVariant(Product product, String sku, long priceMinor, int availableQty,
            int safetyStock, VariantStatus status) {
        return variantRepository.save(new ProductVariant(
                UUID.randomUUID(),
                product,
                sku,
                "规格 " + sku,
                Map.of("spec", "standard"),
                priceMinor,
                "CNY",
                availableQty,
                safetyStock,
                status));
    }

    private static Map<String, Object> image(String key, String alt, int width, int height) {
        return Map.of("key", key, "alt", alt, "width", width, "height", height);
    }

    @SuppressWarnings("unchecked")
    private static List<String> readStrings(MvcResult result, String path) throws Exception {
        String body = result.getResponse().getContentAsString(StandardCharsets.UTF_8);
        Object value = JsonPath.read(body, path);
        return ((List<Object>) value).stream().map(String::valueOf).toList();
    }

    private static String readCursor(MvcResult result) throws Exception {
        String body = result.getResponse().getContentAsString(StandardCharsets.UTF_8);
        return JsonPath.read(body, "$.nextCursor");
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
