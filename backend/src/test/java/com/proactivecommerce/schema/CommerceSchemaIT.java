package com.proactivecommerce.schema;

import static org.assertj.core.api.Assertions.assertThat;
import static org.junit.jupiter.api.Assertions.assertThrows;

import java.sql.Connection;
import java.sql.DriverManager;
import java.sql.PreparedStatement;
import java.sql.ResultSet;
import java.sql.SQLException;
import java.util.ArrayList;
import java.util.List;
import java.util.UUID;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.Future;
import java.util.concurrent.TimeUnit;
import org.flywaydb.core.Flyway;
import org.flywaydb.core.api.output.MigrateResult;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.BeforeAll;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;

/**
 * Real PostgreSQL tests for the commerce Flyway baseline.
 *
 * <p>Run with {@code ./mvnw verify -Ppostgres-it} after exporting
 * {@code COMMERCE_TEST_DATABASE_URL}, {@code COMMERCE_TEST_DATABASE_USERNAME}
 * and {@code COMMERCE_TEST_DATABASE_PASSWORD}. Every test creates a unique,
 * otherwise empty schema, applies the production migration there, and drops
 * the schema afterwards; existing business tables are never touched.
 */
class CommerceSchemaIT {

    private static final String URL = System.getenv("COMMERCE_TEST_DATABASE_URL");
    private static final String USERNAME = System.getenv("COMMERCE_TEST_DATABASE_USERNAME");
    private static final String PASSWORD = System.getenv("COMMERCE_TEST_DATABASE_PASSWORD");

    private static final UUID MERCHANT_ID = UUID.fromString("10000000-0000-0000-0000-000000000001");
    private static final UUID CUSTOMER_ID = UUID.fromString("10000000-0000-0000-0000-000000000002");
    private static final UUID PRODUCT_ID = UUID.fromString("10000000-0000-0000-0000-000000000003");
    private static final UUID VARIANT_ID = UUID.fromString("10000000-0000-0000-0000-000000000004");
    private static final UUID CART_ITEM_ID = UUID.fromString("10000000-0000-0000-0000-000000000005");
    private static final UUID ORDER_ID = UUID.fromString("10000000-0000-0000-0000-000000000006");
    private static final UUID EVENT_ID = UUID.fromString("10000000-0000-0000-0000-000000000007");
    private static final UUID STAGED_CHANGE_ID = UUID.fromString("10000000-0000-0000-0000-000000000008");
    private static final UUID MARKETING_ITEM_ID = UUID.fromString("10000000-0000-0000-0000-000000000009");

    private static final List<String> BUSINESS_TABLES = List.of(
            "cart_items", "customers", "events", "marketing_items", "merchants",
            "orders", "product_variants", "products", "staged_changes");

    private static final List<String> EXPECTED_INDEXES = List.of(
            "customers_merchant_id_idx",
            "products_merchant_status_idx",
            "products_category_idx",
            "product_variants_product_idx",
            "cart_items_customer_merchant_idx",
            "orders_customer_created_idx",
            "orders_merchant_created_idx",
            "events_pending_idx",
            "events_type_occurred_idx",
            "staged_changes_merchant_status_idx",
            "staged_changes_expiry_idx",
            "marketing_items_merchant_kind_status_idx",
            "product_variants_sku_key",
            "cart_items_customer_variant_key",
            "orders_idempotency_key_key",
            "staged_changes_idempotency_key_key");

    private String schema;
    private Flyway flyway;
    private MigrateResult migration;

    @BeforeAll
    static void requireTestDatabaseConfiguration() {
        if (isBlank(URL) || isBlank(USERNAME) || isBlank(PASSWORD)) {
            throw new IllegalStateException(
                    "缺少 COMMERCE_TEST_DATABASE_URL / COMMERCE_TEST_DATABASE_USERNAME / "
                            + "COMMERCE_TEST_DATABASE_PASSWORD；请先导出 .env 再运行 ./mvnw verify -Ppostgres-it");
        }
    }

    @BeforeEach
    void migrateIntoEmptySchema() throws SQLException {
        schema = "it_" + UUID.randomUUID().toString().replace("-", "").substring(0, 12);
        try (Connection connection = rawConnection();
                var statement = connection.createStatement()) {
            statement.execute("CREATE SCHEMA " + schema);
        }
        flyway = Flyway.configure()
                .dataSource(URL, USERNAME, PASSWORD)
                .locations("classpath:db/migration")
                .schemas(schema)
                .defaultSchema(schema)
                .createSchemas(false)
                .cleanDisabled(true)
                .load();
        migration = flyway.migrate();
    }

    @AfterEach
    void dropTestSchema() throws SQLException {
        if (schema == null) {
            return;
        }
        try (Connection connection = rawConnection();
                var statement = connection.createStatement()) {
            statement.execute("DROP SCHEMA IF EXISTS " + schema + " CASCADE");
        }
    }

    @Test
    void migrationAppliesOnceAndCanBeValidatedRepeatedly() throws SQLException {
        assertThat(migration.success).isTrue();
        assertThat(migration.migrationsExecuted).isEqualTo(1);
        assertThat(flyway.info().current().getVersion().getVersion()).isEqualTo("1");
        assertThat(flyway.info().pending()).isEmpty();

        flyway.validate();
        MigrateResult repeated = flyway.migrate();

        assertThat(repeated.success).isTrue();
        assertThat(repeated.migrationsExecuted).isZero();
        try (Connection connection = connection()) {
            assertThat(queryStrings(connection,
                    "SELECT version FROM flyway_schema_history WHERE success = true"))
                    .containsExactly("1");
        }
    }

    @Test
    void createsOnlyTheDocumentedTablesIndexesAndUniqueKeys() throws SQLException {
        try (Connection connection = connection()) {
            assertThat(queryStrings(connection,
                    "SELECT table_name FROM information_schema.tables "
                            + "WHERE table_schema = ? AND table_type = 'BASE TABLE' "
                            + "AND table_name <> 'flyway_schema_history' ORDER BY table_name",
                    schema))
                    .containsExactlyElementsOf(BUSINESS_TABLES);

            assertThat(queryStrings(connection,
                    "SELECT indexname FROM pg_indexes WHERE schemaname = ?",
                    schema))
                    .containsAll(EXPECTED_INDEXES);

            assertThat(queryStrings(connection,
                    "SELECT constraint_name FROM information_schema.table_constraints "
                            + "WHERE table_schema = ? AND constraint_type = 'UNIQUE'",
                    schema))
                    .containsExactlyInAnyOrder(
                            "product_variants_sku_key",
                            "cart_items_customer_variant_key",
                            "orders_idempotency_key_key",
                            "staged_changes_idempotency_key_key");
        }
    }

    @Test
    void appliesDocumentedDefaults() throws SQLException {
        try (Connection connection = connection()) {
            insertMerchant(connection, MERCHANT_ID);
            insertCustomer(connection, CUSTOMER_ID, MERCHANT_ID);
            insertProduct(connection, PRODUCT_ID, MERCHANT_ID);
            insertVariant(connection, VARIANT_ID, PRODUCT_ID, "SKU-DEFAULT");
            insertEvent(connection, EVENT_ID);
            insertMarketingItem(connection, MARKETING_ITEM_ID, MERCHANT_ID, "PROMOTION");

            assertThat(queryString(connection,
                    "SELECT policies::text FROM merchants WHERE id = ?", MERCHANT_ID)).isEqualTo("[]");
            assertThat(queryString(connection,
                    "SELECT proactive_opt_in::text FROM customers WHERE id = ?", CUSTOMER_ID))
                    .isEqualTo("false");
            assertThat(queryString(connection,
                    "SELECT locale FROM customers WHERE id = ?", CUSTOMER_ID)).isEqualTo("zh-CN");
            assertThat(queryString(connection,
                    "SELECT status FROM products WHERE id = ?", PRODUCT_ID)).isEqualTo("DRAFT");
            assertThat(queryString(connection,
                    "SELECT version::text FROM products WHERE id = ?", PRODUCT_ID)).isEqualTo("1");
            assertThat(queryString(connection,
                    "SELECT images::text FROM products WHERE id = ?", PRODUCT_ID)).isEqualTo("[]");
            assertThat(queryString(connection,
                    "SELECT attributes::text FROM products WHERE id = ?", PRODUCT_ID)).isEqualTo("{}");
            assertThat(queryString(connection,
                    "SELECT available_qty::text FROM product_variants WHERE id = ?", VARIANT_ID))
                    .isEqualTo("0");
            assertThat(queryString(connection,
                    "SELECT safety_stock::text FROM product_variants WHERE id = ?", VARIANT_ID))
                    .isEqualTo("0");
            assertThat(queryString(connection,
                    "SELECT status FROM product_variants WHERE id = ?", VARIANT_ID)).isEqualTo("ACTIVE");
            assertThat(queryString(connection,
                    "SELECT version::text FROM product_variants WHERE id = ?", VARIANT_ID))
                    .isEqualTo("1");
            assertThat(queryString(connection,
                    "SELECT status FROM events WHERE event_id = ?", EVENT_ID)).isEqualTo("PENDING");
            assertThat(queryString(connection,
                    "SELECT attempts::text FROM events WHERE event_id = ?", EVENT_ID)).isEqualTo("0");
            assertThat(queryString(connection,
                    "SELECT schema_version::text FROM events WHERE event_id = ?", EVENT_ID))
                    .isEqualTo("1");
            assertThat(queryString(connection,
                    "SELECT payload::text FROM events WHERE event_id = ?", EVENT_ID)).isEqualTo("{}");
            assertThat(queryString(connection,
                    "SELECT CASE WHEN available_at IS NOT NULL THEN 'true' ELSE 'false' END "
                            + "FROM events WHERE event_id = ?", EVENT_ID))
                    .isEqualTo("true");
            assertThat(queryString(connection,
                    "SELECT status FROM marketing_items WHERE id = ?", MARKETING_ITEM_ID))
                    .isEqualTo("DRAFT");
            assertThat(queryString(connection,
                    "SELECT version::text FROM marketing_items WHERE id = ?", MARKETING_ITEM_ID))
                    .isEqualTo("1");
            assertThat(queryString(connection,
                    "SELECT rule::text FROM marketing_items WHERE id = ?", MARKETING_ITEM_ID))
                    .isEqualTo("{}");
        }
    }

    @Test
    void rejectsDuplicateSkuCartItemIdempotencyKeyAndEventId() throws SQLException {
        try (Connection connection = connection()) {
            insertCatalogGraph(connection);

            SQLException duplicateSku = expectSqlFailure(connection,
                    "INSERT INTO product_variants "
                            + "(id, product_id, sku, title, price_minor, currency) "
                            + "VALUES (?, ?, 'SKU-BASE', '重复 SKU', 1000, 'CNY')",
                    UUID.randomUUID(), PRODUCT_ID);
            assertViolation(duplicateSku, "23505", "product_variants_sku_key");

            UUID secondVariant = UUID.randomUUID();
            insertVariant(connection, secondVariant, PRODUCT_ID, "SKU-SECOND");
            insertCartItem(connection, CART_ITEM_ID, secondVariant, 1);
            SQLException duplicateCartItem = expectSqlFailure(connection,
                    "INSERT INTO cart_items (id, customer_id, merchant_id, variant_id, quantity) "
                            + "VALUES (?, ?, ?, ?, 1)",
                    UUID.randomUUID(), CUSTOMER_ID, MERCHANT_ID, secondVariant);
            assertViolation(duplicateCartItem, "23505", "cart_items_customer_variant_key");

            insertOrder(connection, ORDER_ID, "order-key-1");
            SQLException duplicateOrder = expectSqlFailure(connection,
                    "INSERT INTO orders "
                            + "(id, customer_id, merchant_id, status, subtotal_minor, discount_minor, "
                            + "total_minor, currency, items, idempotency_key) "
                            + "VALUES (?, ?, ?, 'CONFIRMED', 1000, 0, 1000, 'CNY', '[]'::jsonb, 'order-key-1')",
                    UUID.randomUUID(), CUSTOMER_ID, MERCHANT_ID);
            assertViolation(duplicateOrder, "23505", "orders_idempotency_key_key");

            insertEvent(connection, EVENT_ID);
            SQLException duplicateEvent = expectSqlFailure(connection,
                    "INSERT INTO events (event_id, event_type, occurred_at) "
                            + "VALUES (?, 'behavior.event.recorded', now())",
                    EVENT_ID);
            assertViolation(duplicateEvent, "23505", "events_pkey");

            insertStagedChange(connection, STAGED_CHANGE_ID, "change-key-1");
            SQLException duplicateChange = expectSqlFailure(connection,
                    "INSERT INTO staged_changes "
                            + "(id, merchant_id, change_type, target_type, target_id, proposed_payload, "
                            + "rationale, requested_by_type, requested_by_id, idempotency_key, base_version) "
                            + "VALUES (?, ?, 'PRODUCT_UPDATE', 'PRODUCT', ?, '{}'::jsonb, '重复幂等键', "
                            + "'AGENT', ?, 'change-key-1', 1)",
                    UUID.randomUUID(), MERCHANT_ID, PRODUCT_ID, CUSTOMER_ID);
            assertViolation(duplicateChange, "23505", "staged_changes_idempotency_key_key");
        }
    }

    @Test
    void rejectsInvalidForeignKeys() throws SQLException {
        try (Connection connection = connection()) {
            SQLException customerMerchant = expectSqlFailure(connection,
                    "INSERT INTO customers (id, merchant_id, display_name) VALUES (?, ?, '客户')",
                    UUID.randomUUID(), UUID.randomUUID());
            assertViolation(customerMerchant, "23503", "customers_merchant_id_fkey");

            insertMerchant(connection, MERCHANT_ID);
            insertCustomer(connection, CUSTOMER_ID, MERCHANT_ID);
            insertProduct(connection, PRODUCT_ID, MERCHANT_ID);

            SQLException productMerchant = expectSqlFailure(connection,
                    "INSERT INTO products (id, merchant_id, title, category) VALUES (?, ?, '商品', '分类')",
                    UUID.randomUUID(), UUID.randomUUID());
            assertViolation(productMerchant, "23503", "products_merchant_id_fkey");

            SQLException variantProduct = expectSqlFailure(connection,
                    "INSERT INTO product_variants "
                            + "(id, product_id, sku, title, price_minor, currency) "
                            + "VALUES (?, ?, 'SKU-ORPHAN', '规格', 1000, 'CNY')",
                    UUID.randomUUID(), UUID.randomUUID());
            assertViolation(variantProduct, "23503", "product_variants_product_id_fkey");

            SQLException cartVariant = expectSqlFailure(connection,
                    "INSERT INTO cart_items (id, customer_id, merchant_id, variant_id, quantity) "
                            + "VALUES (?, ?, ?, ?, 1)",
                    UUID.randomUUID(), CUSTOMER_ID, MERCHANT_ID, UUID.randomUUID());
            assertViolation(cartVariant, "23503", "cart_items_variant_id_fkey");

            SQLException orderCustomer = expectSqlFailure(connection,
                    "INSERT INTO orders "
                            + "(id, customer_id, merchant_id, status, subtotal_minor, discount_minor, "
                            + "total_minor, currency, items, idempotency_key) "
                            + "VALUES (?, ?, ?, 'CONFIRMED', 1000, 0, 1000, 'CNY', '[]'::jsonb, 'order-orphan')",
                    UUID.randomUUID(), UUID.randomUUID(), MERCHANT_ID);
            assertViolation(orderCustomer, "23503", "orders_customer_id_fkey");

            SQLException eventMerchant = expectSqlFailure(connection,
                    "INSERT INTO events (event_id, event_type, occurred_at, merchant_id) "
                            + "VALUES (?, 'order.placed', now(), ?)",
                    UUID.randomUUID(), UUID.randomUUID());
            assertViolation(eventMerchant, "23503", "events_merchant_id_fkey");

            SQLException changeMerchant = expectSqlFailure(connection,
                    "INSERT INTO staged_changes "
                            + "(id, merchant_id, change_type, target_type, target_id, proposed_payload, "
                            + "rationale, requested_by_type, requested_by_id, idempotency_key, base_version) "
                            + "VALUES (?, ?, 'PRODUCT_UPDATE', 'PRODUCT', ?, '{}'::jsonb, '孤立变更', "
                            + "'AGENT', ?, 'change-orphan', 1)",
                    UUID.randomUUID(), UUID.randomUUID(), PRODUCT_ID, CUSTOMER_ID);
            assertViolation(changeMerchant, "23503", "staged_changes_merchant_id_fkey");

            SQLException marketingMerchant = expectSqlFailure(connection,
                    "INSERT INTO marketing_items (id, merchant_id, kind, name) "
                            + "VALUES (?, ?, 'PROMOTION', '孤立活动')",
                    UUID.randomUUID(), UUID.randomUUID());
            assertViolation(marketingMerchant, "23503", "marketing_items_merchant_id_fkey");
        }
    }

    @Test
    void rejectsNegativeInventoryBadQuantitiesAndWrongJsonShapes() throws SQLException {
        try (Connection connection = connection()) {
            insertCatalogGraph(connection);

            SQLException negativeAvailable = expectSqlFailure(connection,
                    "INSERT INTO product_variants "
                            + "(id, product_id, sku, title, price_minor, currency, available_qty) "
                            + "VALUES (?, ?, 'SKU-NEG-AVAIL', '规格', 1000, 'CNY', -1)",
                    UUID.randomUUID(), PRODUCT_ID);
            assertViolation(negativeAvailable, "23514", "product_variants_available_qty_non_negative");

            SQLException negativeSafety = expectSqlFailure(connection,
                    "INSERT INTO product_variants "
                            + "(id, product_id, sku, title, price_minor, currency, safety_stock) "
                            + "VALUES (?, ?, 'SKU-NEG-SAFETY', '规格', 1000, 'CNY', -1)",
                    UUID.randomUUID(), PRODUCT_ID);
            assertViolation(negativeSafety, "23514", "product_variants_safety_stock_non_negative");

            SQLException negativePrice = expectSqlFailure(connection,
                    "INSERT INTO product_variants "
                            + "(id, product_id, sku, title, price_minor, currency) "
                            + "VALUES (?, ?, 'SKU-NEG-PRICE', '规格', -1, 'CNY')",
                    UUID.randomUUID(), PRODUCT_ID);
            assertViolation(negativePrice, "23514", "product_variants_price_non_negative");

            SQLException zeroQuantity = expectSqlFailure(connection,
                    "INSERT INTO cart_items (id, customer_id, merchant_id, variant_id, quantity) "
                            + "VALUES (?, ?, ?, ?, 0)",
                    UUID.randomUUID(), CUSTOMER_ID, MERCHANT_ID, VARIANT_ID);
            assertViolation(zeroQuantity, "23514", "cart_items_quantity_positive");

            SQLException imagesObject = expectSqlFailure(connection,
                    "UPDATE products SET images = '{}'::jsonb WHERE id = ?", PRODUCT_ID);
            assertViolation(imagesObject, "23514", "products_images_array");

            SQLException attributesArray = expectSqlFailure(connection,
                    "UPDATE products SET attributes = '[]'::jsonb WHERE id = ?", PRODUCT_ID);
            assertViolation(attributesArray, "23514", "products_attributes_object");

            SQLException productStatus = expectSqlFailure(connection,
                    "UPDATE products SET status = 'DELETED' WHERE id = ?", PRODUCT_ID);
            assertViolation(productStatus, "23514", "products_status_allowed");

            SQLException variantCurrency = expectSqlFailure(connection,
                    "UPDATE product_variants SET currency = 'cny' WHERE id = ?", VARIANT_ID);
            assertViolation(variantCurrency, "23514", "product_variants_currency_format");

            insertEvent(connection, EVENT_ID);
            SQLException eventPayload = expectSqlFailure(connection,
                    "UPDATE events SET payload = '[]'::jsonb WHERE event_id = ?", EVENT_ID);
            assertViolation(eventPayload, "23514", "events_payload_object");
        }
    }

    @Test
    void enforcesOrderAmountStatusCurrencyAndSnapshotChecks() throws SQLException {
        try (Connection connection = connection()) {
            insertCatalogGraph(connection);
            insertOrder(connection, ORDER_ID, "order-valid");

            SQLException invalidStatus = expectSqlFailure(connection,
                    "INSERT INTO orders "
                            + "(id, customer_id, merchant_id, status, subtotal_minor, discount_minor, "
                            + "total_minor, currency, items, idempotency_key) "
                            + "VALUES (?, ?, ?, 'PAID', 1000, 0, 1000, 'CNY', '[]'::jsonb, 'order-bad-status')",
                    UUID.randomUUID(), CUSTOMER_ID, MERCHANT_ID);
            assertViolation(invalidStatus, "23514", "orders_status_allowed");

            SQLException totalMismatch = expectSqlFailure(connection,
                    "INSERT INTO orders "
                            + "(id, customer_id, merchant_id, status, subtotal_minor, discount_minor, "
                            + "total_minor, currency, items, idempotency_key) "
                            + "VALUES (?, ?, ?, 'CONFIRMED', 1000, 0, 900, 'CNY', '[]'::jsonb, 'order-bad-total')",
                    UUID.randomUUID(), CUSTOMER_ID, MERCHANT_ID);
            assertViolation(totalMismatch, "23514", "orders_total_matches");

            SQLException discountAboveSubtotal = expectSqlFailure(connection,
                    "INSERT INTO orders "
                            + "(id, customer_id, merchant_id, status, subtotal_minor, discount_minor, "
                            + "total_minor, currency, items, idempotency_key) "
                            + "VALUES (?, ?, ?, 'CONFIRMED', 1000, 1500, 0, 'CNY', '[]'::jsonb, "
                            + "'order-bad-discount')",
                    UUID.randomUUID(), CUSTOMER_ID, MERCHANT_ID);
            assertThat(discountAboveSubtotal.getSQLState()).isEqualTo("23514");

            SQLException badCurrency = expectSqlFailure(connection,
                    "INSERT INTO orders "
                            + "(id, customer_id, merchant_id, status, subtotal_minor, discount_minor, "
                            + "total_minor, currency, items, idempotency_key) "
                            + "VALUES (?, ?, ?, 'CONFIRMED', 1000, 0, 1000, 'CN', '[]'::jsonb, "
                            + "'order-bad-currency')",
                    UUID.randomUUID(), CUSTOMER_ID, MERCHANT_ID);
            assertViolation(badCurrency, "23514", "orders_currency_format");

            SQLException itemsObject = expectSqlFailure(connection,
                    "INSERT INTO orders "
                            + "(id, customer_id, merchant_id, status, subtotal_minor, discount_minor, "
                            + "total_minor, currency, items, idempotency_key) "
                            + "VALUES (?, ?, ?, 'CONFIRMED', 1000, 0, 1000, 'CNY', '{}'::jsonb, "
                            + "'order-bad-items')",
                    UUID.randomUUID(), CUSTOMER_ID, MERCHANT_ID);
            assertViolation(itemsObject, "23514", "orders_items_array");
        }
    }

    @Test
    void enforcesStagedChangeAllowlistAndTargetRules() throws SQLException {
        try (Connection connection = connection()) {
            insertMerchant(connection, MERCHANT_ID);
            insertStagedChange(connection, STAGED_CHANGE_ID, "change-valid");

            insertStagedChangeRow(connection, UUID.randomUUID(), "PROMOTION_UPSERT", "MARKETING_ITEM",
                    null, "{}", "新建促销", "HUMAN", "PENDING", null, "change-new-promotion");

            SQLException targetRequired = expectStagedChangeFailure(connection,
                    "PRODUCT_UPDATE", "PRODUCT", null, "{}", "缺少目标", "AGENT", "PENDING", 1,
                    "change-target-required");
            assertViolation(targetRequired, "23514", "staged_changes_target_required");

            SQLException baseVersionRequired = expectStagedChangeFailure(connection,
                    "PRODUCT_UPDATE", "PRODUCT", PRODUCT_ID, "{}", "缺少基础版本", "AGENT", "PENDING",
                    null, "change-base-required");
            assertViolation(baseVersionRequired, "23514", "staged_changes_update_requires_base_version");

            SQLException unknownChangeType = expectStagedChangeFailure(connection,
                    "DELETE_PRODUCT", "PRODUCT", PRODUCT_ID, "{}", "非法变更类型", "AGENT", "PENDING", 1,
                    "change-type-invalid");
            assertViolation(unknownChangeType, "23514", "staged_changes_change_type_allowed");

            SQLException unknownTargetType = expectStagedChangeFailure(connection,
                    "PRODUCT_UPDATE", "ORDER", PRODUCT_ID, "{}", "非法目标类型", "AGENT", "PENDING", 1,
                    "change-target-type-invalid");
            assertViolation(unknownTargetType, "23514", "staged_changes_target_type_allowed");

            SQLException unknownRequestedBy = expectStagedChangeFailure(connection,
                    "PRODUCT_UPDATE", "PRODUCT", PRODUCT_ID, "{}", "非法来源", "SYSTEM", "PENDING", 1,
                    "change-requested-by-invalid");
            assertViolation(unknownRequestedBy, "23514", "staged_changes_requested_by_type_allowed");

            SQLException blankRationale = expectStagedChangeFailure(connection,
                    "PRODUCT_UPDATE", "PRODUCT", PRODUCT_ID, "{}", "   ", "AGENT", "PENDING", 1,
                    "change-rationale-blank");
            assertViolation(blankRationale, "23514", "staged_changes_rationale_not_empty");

            SQLException payloadArray = expectStagedChangeFailure(connection,
                    "PRODUCT_UPDATE", "PRODUCT", PRODUCT_ID, "[]", "载荷必须是对象", "AGENT", "PENDING", 1,
                    "change-payload-array");
            assertViolation(payloadArray, "23514", "staged_changes_payload_object");

            SQLException baseVersionZero = expectStagedChangeFailure(connection,
                    "PRODUCT_UPDATE", "PRODUCT", PRODUCT_ID, "{}", "基础版本为零", "AGENT", "PENDING", 0,
                    "change-base-zero");
            assertViolation(baseVersionZero, "23514", "staged_changes_base_version_positive");

            SQLException badStatus = expectStagedChangeFailure(connection,
                    "PRODUCT_UPDATE", "PRODUCT", PRODUCT_ID, "{}", "非法状态", "AGENT", "DONE", 1,
                    "change-status-invalid");
            assertViolation(badStatus, "23514", "staged_changes_status_allowed");
        }
    }

    @Test
    void enforcesMarketingItemKindStatusTimeAndJsonChecks() throws SQLException {
        try (Connection connection = connection()) {
            insertMerchant(connection, MERCHANT_ID);
            insertMarketingItem(connection, MARKETING_ITEM_ID, MERCHANT_ID, "PROMOTION");

            SQLException invalidKind = expectSqlFailure(connection,
                    "INSERT INTO marketing_items (id, merchant_id, kind, name) "
                            + "VALUES (?, ?, 'COUPON', '非法种类')",
                    UUID.randomUUID(), MERCHANT_ID);
            assertViolation(invalidKind, "23514", "marketing_items_kind_allowed");

            SQLException invalidStatus = expectSqlFailure(connection,
                    "INSERT INTO marketing_items (id, merchant_id, kind, name, status) "
                            + "VALUES (?, ?, 'PROMOTION', '非法状态', 'PAUSED')",
                    UUID.randomUUID(), MERCHANT_ID);
            assertViolation(invalidStatus, "23514", "marketing_items_status_allowed");

            SQLException blankName = expectSqlFailure(connection,
                    "INSERT INTO marketing_items (id, merchant_id, kind, name) "
                            + "VALUES (?, ?, 'PROMOTION', '   ')",
                    UUID.randomUUID(), MERCHANT_ID);
            assertViolation(blankName, "23514", "marketing_items_name_not_empty");

            SQLException zeroVersion = expectSqlFailure(connection,
                    "INSERT INTO marketing_items (id, merchant_id, kind, name, version) "
                            + "VALUES (?, ?, 'PROMOTION', '零版本', 0)",
                    UUID.randomUUID(), MERCHANT_ID);
            assertViolation(zeroVersion, "23514", "marketing_items_version_positive");

            SQLException invalidTimeRange = expectSqlFailure(connection,
                    "INSERT INTO marketing_items (id, merchant_id, kind, name, starts_at, ends_at) "
                            + "VALUES (?, ?, 'CAMPAIGN', '错误时间范围', now(), now() - interval '1 day')",
                    UUID.randomUUID(), MERCHANT_ID);
            assertViolation(invalidTimeRange, "23514", "marketing_items_time_range");

            SQLException ruleArray = expectSqlFailure(connection,
                    "INSERT INTO marketing_items (id, merchant_id, kind, name, rule) "
                            + "VALUES (?, ?, 'PROMOTION', '规则不是对象', '[]'::jsonb)",
                    UUID.randomUUID(), MERCHANT_ID);
            assertViolation(ruleArray, "23514", "marketing_items_rule_object");

            SQLException contentArray = expectSqlFailure(connection,
                    "INSERT INTO marketing_items (id, merchant_id, kind, name, content) "
                            + "VALUES (?, ?, 'PROMOTION', '内容不是对象', '[]'::jsonb)",
                    UUID.randomUUID(), MERCHANT_ID);
            assertViolation(contentArray, "23514", "marketing_items_content_object");
        }
    }

    @Test
    void optimisticVersionPredicateProducesASingleWinnerUnderConcurrency() throws Exception {
        try (Connection setup = connection()) {
            insertMerchant(setup, MERCHANT_ID);
            insertProduct(setup, PRODUCT_ID, MERCHANT_ID);
        }

        ExecutorService executor = Executors.newSingleThreadExecutor();
        try (Connection first = connection(); Connection second = connection()) {
            first.setAutoCommit(false);
            int firstRows = update(first,
                    "UPDATE products SET title = 'first-writer', version = version + 1 "
                            + "WHERE id = ? AND version = 1",
                    PRODUCT_ID);
            assertThat(firstRows).isEqualTo(1);

            CountDownLatch aboutToUpdate = new CountDownLatch(1);
            Future<Integer> secondRows = executor.submit(() -> {
                aboutToUpdate.countDown();
                return update(second,
                        "UPDATE products SET title = 'second-writer', version = version + 1 "
                                + "WHERE id = ? AND version = 1",
                        PRODUCT_ID);
            });
            assertThat(aboutToUpdate.await(5, TimeUnit.SECONDS)).isTrue();
            first.commit();

            assertThat(secondRows.get(10, TimeUnit.SECONDS)).isZero();
        } finally {
            executor.shutdownNow();
        }

        try (Connection connection = connection()) {
            assertThat(queryString(connection,
                    "SELECT version::text FROM products WHERE id = ?", PRODUCT_ID)).isEqualTo("2");
            assertThat(queryString(connection,
                    "SELECT title FROM products WHERE id = ?", PRODUCT_ID)).isEqualTo("first-writer");
        }
    }

    private void insertCatalogGraph(Connection connection) throws SQLException {
        insertMerchant(connection, MERCHANT_ID);
        insertCustomer(connection, CUSTOMER_ID, MERCHANT_ID);
        insertProduct(connection, PRODUCT_ID, MERCHANT_ID);
        insertVariant(connection, VARIANT_ID, PRODUCT_ID, "SKU-BASE");
    }

    private void insertMerchant(Connection connection, UUID id) throws SQLException {
        update(connection,
                "INSERT INTO merchants (id, name, timezone, currency) "
                        + "VALUES (?, '测试商家', 'Asia/Shanghai', 'CNY')",
                id);
    }

    private void insertCustomer(Connection connection, UUID id, UUID merchantId) throws SQLException {
        update(connection,
                "INSERT INTO customers (id, merchant_id, display_name) VALUES (?, ?, '测试客户')",
                id, merchantId);
    }

    private void insertProduct(Connection connection, UUID id, UUID merchantId) throws SQLException {
        update(connection,
                "INSERT INTO products (id, merchant_id, title, category) VALUES (?, ?, '测试商品', '测试分类')",
                id, merchantId);
    }

    private void insertVariant(Connection connection, UUID id, UUID productId, String sku) throws SQLException {
        update(connection,
                "INSERT INTO product_variants "
                        + "(id, product_id, sku, title, price_minor, currency) "
                        + "VALUES (?, ?, ?, '标准规格', 1000, 'CNY')",
                id, productId, sku);
    }

    private void insertCartItem(Connection connection, UUID id, UUID variantId, int quantity) throws SQLException {
        update(connection,
                "INSERT INTO cart_items (id, customer_id, merchant_id, variant_id, quantity) "
                        + "VALUES (?, ?, ?, ?, ?)",
                id, CUSTOMER_ID, MERCHANT_ID, variantId, quantity);
    }

    private void insertOrder(Connection connection, UUID id, String idempotencyKey) throws SQLException {
        update(connection,
                "INSERT INTO orders "
                        + "(id, customer_id, merchant_id, status, subtotal_minor, discount_minor, "
                        + "total_minor, currency, items, idempotency_key) "
                        + "VALUES (?, ?, ?, 'CONFIRMED', 1000, 0, 1000, 'CNY', '[]'::jsonb, ?)",
                id, CUSTOMER_ID, MERCHANT_ID, idempotencyKey);
    }

    private void insertEvent(Connection connection, UUID eventId) throws SQLException {
        update(connection,
                "INSERT INTO events (event_id, event_type, occurred_at) "
                        + "VALUES (?, 'behavior.event.recorded', now())",
                eventId);
    }

    private void insertStagedChange(Connection connection, UUID id, String idempotencyKey) throws SQLException {
        insertStagedChangeRow(connection, id, "PRODUCT_UPDATE", "PRODUCT", PRODUCT_ID,
                "{}", "测试变更", "AGENT", "PENDING", 1, idempotencyKey);
    }

    private SQLException expectStagedChangeFailure(Connection connection, String changeType,
            String targetType, UUID targetId, String payload, String rationale, String requestedByType,
            String status, Integer baseVersion, String idempotencyKey) {
        return expectSqlFailure(connection,
                "INSERT INTO staged_changes "
                        + "(id, merchant_id, change_type, target_type, target_id, proposed_payload, "
                        + "rationale, status, requested_by_type, requested_by_id, idempotency_key, base_version) "
                        + "VALUES (?, ?, ?, ?, ?, ?::jsonb, ?, ?, ?, ?, ?, ?)",
                UUID.randomUUID(), MERCHANT_ID, changeType, targetType, targetId, payload,
                rationale, status, requestedByType, CUSTOMER_ID, idempotencyKey, baseVersion);
    }

    private void insertStagedChangeRow(Connection connection, UUID id, String changeType,
            String targetType, UUID targetId, String payload, String rationale, String requestedByType,
            String status, Integer baseVersion, String idempotencyKey) throws SQLException {
        update(connection,
                "INSERT INTO staged_changes "
                        + "(id, merchant_id, change_type, target_type, target_id, proposed_payload, "
                        + "rationale, status, requested_by_type, requested_by_id, idempotency_key, base_version) "
                        + "VALUES (?, ?, ?, ?, ?, ?::jsonb, ?, ?, ?, ?, ?, ?)",
                id, MERCHANT_ID, changeType, targetType, targetId, payload,
                rationale, status, requestedByType, CUSTOMER_ID, idempotencyKey, baseVersion);
    }

    private void insertMarketingItem(Connection connection, UUID id, UUID merchantId, String kind)
            throws SQLException {
        update(connection,
                "INSERT INTO marketing_items (id, merchant_id, kind, name) VALUES (?, ?, ?, '测试活动')",
                id, merchantId, kind);
    }

    private SQLException expectSqlFailure(Connection connection, String sql, Object... args) {
        return assertThrows(SQLException.class, () -> update(connection, sql, args));
    }

    private static void assertViolation(SQLException exception, String sqlState, String messagePart) {
        assertThat(exception.getSQLState()).as(exception.getMessage()).isEqualTo(sqlState);
        assertThat(exception.getMessage()).contains(messagePart);
    }

    private Connection connection() throws SQLException {
        Connection connection = rawConnection();
        try (var statement = connection.createStatement()) {
            statement.execute("SET search_path TO " + schema);
        }
        return connection;
    }

    private static Connection rawConnection() throws SQLException {
        return DriverManager.getConnection(URL, USERNAME, PASSWORD);
    }

    private static int update(Connection connection, String sql, Object... args) throws SQLException {
        try (PreparedStatement statement = connection.prepareStatement(sql)) {
            bind(statement, args);
            return statement.executeUpdate();
        }
    }

    private static List<String> queryStrings(Connection connection, String sql, Object... args)
            throws SQLException {
        try (PreparedStatement statement = connection.prepareStatement(sql)) {
            bind(statement, args);
            try (ResultSet resultSet = statement.executeQuery()) {
                List<String> values = new ArrayList<>();
                while (resultSet.next()) {
                    values.add(resultSet.getString(1));
                }
                return values;
            }
        }
    }

    private static String queryString(Connection connection, String sql, Object... args) throws SQLException {
        List<String> values = queryStrings(connection, sql, args);
        assertThat(values).as("query should return exactly one row: " + sql).hasSize(1);
        return values.get(0);
    }

    private static void bind(PreparedStatement statement, Object... args) throws SQLException {
        for (int index = 0; index < args.length; index++) {
            statement.setObject(index + 1, args[index]);
        }
    }

    private static boolean isBlank(String value) {
        return value == null || value.isBlank();
    }
}
