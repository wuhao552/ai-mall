-- commerce 库精简基线：9 张表覆盖商品、购物车、订单、事件、审批和营销。
-- 审计日志与 Agent 运行明细不单独建表；审批记录保留在 staged_changes，
-- 商品图片和订单条目分别保存在 products.images 与 orders.items 的 JSONB 中。

CREATE TABLE merchants (
    id uuid PRIMARY KEY,
    name text NOT NULL,
    timezone text NOT NULL,
    currency text NOT NULL,
    policies jsonb NOT NULL DEFAULT '[]'::jsonb,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT merchants_name_not_empty CHECK (char_length(btrim(name)) > 0),
    CONSTRAINT merchants_timezone_not_empty CHECK (char_length(btrim(timezone)) > 0),
    CONSTRAINT merchants_currency_format CHECK (currency ~ '^[A-Z]{3}$'),
    CONSTRAINT merchants_policies_array CHECK (jsonb_typeof(policies) = 'array')
);

CREATE TABLE customers (
    id uuid PRIMARY KEY,
    merchant_id uuid NOT NULL REFERENCES merchants (id),
    display_name text NOT NULL,
    locale text NOT NULL DEFAULT 'zh-CN',
    timezone text NOT NULL DEFAULT 'Asia/Shanghai',
    proactive_opt_in boolean NOT NULL DEFAULT false,
    proactive_opt_in_updated_at timestamptz,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT customers_display_name_not_empty CHECK (char_length(btrim(display_name)) > 0)
);

CREATE INDEX customers_merchant_id_idx ON customers (merchant_id);

CREATE TABLE products (
    id uuid PRIMARY KEY,
    merchant_id uuid NOT NULL REFERENCES merchants (id),
    title text NOT NULL,
    category text NOT NULL,
    description text NOT NULL DEFAULT '',
    images jsonb NOT NULL DEFAULT '[]'::jsonb,
    attributes jsonb NOT NULL DEFAULT '{}'::jsonb,
    status text NOT NULL DEFAULT 'DRAFT',
    version integer NOT NULL DEFAULT 1,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT products_title_not_empty CHECK (char_length(btrim(title)) > 0),
    CONSTRAINT products_category_not_empty CHECK (char_length(btrim(category)) > 0),
    CONSTRAINT products_status_allowed CHECK (status IN ('DRAFT', 'ACTIVE', 'ARCHIVED')),
    CONSTRAINT products_version_positive CHECK (version > 0),
    CONSTRAINT products_images_array CHECK (jsonb_typeof(images) = 'array'),
    CONSTRAINT products_attributes_object CHECK (jsonb_typeof(attributes) = 'object')
);

CREATE INDEX products_merchant_status_idx ON products (merchant_id, status);
CREATE INDEX products_category_idx ON products (category);

CREATE TABLE product_variants (
    id uuid PRIMARY KEY,
    product_id uuid NOT NULL REFERENCES products (id) ON DELETE CASCADE,
    sku text NOT NULL,
    title text NOT NULL,
    attributes jsonb NOT NULL DEFAULT '{}'::jsonb,
    price_minor bigint NOT NULL,
    currency text NOT NULL,
    available_qty integer NOT NULL DEFAULT 0,
    safety_stock integer NOT NULL DEFAULT 0,
    status text NOT NULL DEFAULT 'ACTIVE',
    version integer NOT NULL DEFAULT 1,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT product_variants_sku_key UNIQUE (sku),
    CONSTRAINT product_variants_title_not_empty CHECK (char_length(btrim(title)) > 0),
    CONSTRAINT product_variants_sku_not_empty CHECK (char_length(btrim(sku)) > 0),
    CONSTRAINT product_variants_price_non_negative CHECK (price_minor >= 0),
    CONSTRAINT product_variants_available_qty_non_negative CHECK (available_qty >= 0),
    CONSTRAINT product_variants_safety_stock_non_negative CHECK (safety_stock >= 0),
    CONSTRAINT product_variants_status_allowed CHECK (status IN ('ACTIVE', 'INACTIVE')),
    CONSTRAINT product_variants_version_positive CHECK (version > 0),
    CONSTRAINT product_variants_currency_format CHECK (currency ~ '^[A-Z]{3}$'),
    CONSTRAINT product_variants_attributes_object CHECK (jsonb_typeof(attributes) = 'object')
);

CREATE INDEX product_variants_product_idx ON product_variants (product_id);

CREATE TABLE cart_items (
    id uuid PRIMARY KEY,
    customer_id uuid NOT NULL REFERENCES customers (id) ON DELETE CASCADE,
    merchant_id uuid NOT NULL REFERENCES merchants (id),
    variant_id uuid NOT NULL REFERENCES product_variants (id) ON DELETE CASCADE,
    quantity integer NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT cart_items_customer_variant_key UNIQUE (customer_id, variant_id),
    CONSTRAINT cart_items_quantity_positive CHECK (quantity > 0)
);

CREATE INDEX cart_items_customer_merchant_idx ON cart_items (customer_id, merchant_id);

CREATE TABLE orders (
    id uuid PRIMARY KEY,
    customer_id uuid NOT NULL REFERENCES customers (id),
    merchant_id uuid NOT NULL REFERENCES merchants (id),
    status text NOT NULL,
    subtotal_minor bigint NOT NULL,
    discount_minor bigint NOT NULL DEFAULT 0,
    total_minor bigint NOT NULL,
    currency text NOT NULL,
    items jsonb NOT NULL,
    idempotency_key text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    confirmed_at timestamptz,
    cancelled_at timestamptz,
    updated_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT orders_idempotency_key_key UNIQUE (idempotency_key),
    CONSTRAINT orders_status_allowed CHECK (status IN ('CREATED', 'CONFIRMED', 'CANCELLED')),
    CONSTRAINT orders_subtotal_non_negative CHECK (subtotal_minor >= 0),
    CONSTRAINT orders_discount_non_negative CHECK (discount_minor >= 0),
    CONSTRAINT orders_total_non_negative CHECK (total_minor >= 0),
    CONSTRAINT orders_discount_within_subtotal CHECK (discount_minor <= subtotal_minor),
    CONSTRAINT orders_total_matches CHECK (total_minor = subtotal_minor - discount_minor),
    CONSTRAINT orders_currency_format CHECK (currency ~ '^[A-Z]{3}$'),
    CONSTRAINT orders_items_array CHECK (jsonb_typeof(items) = 'array')
);

CREATE INDEX orders_customer_created_idx ON orders (customer_id, created_at DESC);
CREATE INDEX orders_merchant_created_idx ON orders (merchant_id, created_at DESC);

CREATE TABLE events (
    event_id uuid PRIMARY KEY,
    event_type text NOT NULL,
    schema_version integer NOT NULL DEFAULT 1,
    occurred_at timestamptz NOT NULL,
    merchant_id uuid REFERENCES merchants (id),
    customer_id uuid REFERENCES customers (id),
    payload jsonb NOT NULL DEFAULT '{}'::jsonb,
    trace_id uuid,
    status text NOT NULL DEFAULT 'PENDING',
    attempts integer NOT NULL DEFAULT 0,
    available_at timestamptz NOT NULL DEFAULT now(),
    published_at timestamptz,
    last_error text,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT events_event_type_not_empty CHECK (char_length(btrim(event_type)) > 0),
    CONSTRAINT events_schema_version_positive CHECK (schema_version > 0),
    CONSTRAINT events_status_allowed CHECK (status IN ('PENDING', 'PUBLISHED', 'FAILED')),
    CONSTRAINT events_attempts_non_negative CHECK (attempts >= 0),
    CONSTRAINT events_payload_object CHECK (jsonb_typeof(payload) = 'object')
);

CREATE INDEX events_pending_idx ON events (status, available_at);
CREATE INDEX events_type_occurred_idx ON events (event_type, occurred_at DESC);

CREATE TABLE staged_changes (
    id uuid PRIMARY KEY,
    merchant_id uuid NOT NULL REFERENCES merchants (id),
    change_type text NOT NULL,
    target_type text NOT NULL,
    target_id uuid,
    proposed_payload jsonb NOT NULL,
    rationale text NOT NULL,
    status text NOT NULL DEFAULT 'PENDING',
    requested_by_type text NOT NULL,
    requested_by_id uuid NOT NULL,
    idempotency_key text NOT NULL,
    base_version integer,
    decided_by uuid,
    decided_at timestamptz,
    applied_at timestamptz,
    decision_note text,
    expires_at timestamptz,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT staged_changes_idempotency_key_key UNIQUE (idempotency_key),
    CONSTRAINT staged_changes_change_type_allowed CHECK (
        change_type IN (
            'PRODUCT_UPDATE',
            'VARIANT_PRICE_UPDATE',
            'INVENTORY_ADJUST',
            'PROMOTION_UPSERT',
            'CAMPAIGN_UPSERT'
        )
    ),
    CONSTRAINT staged_changes_target_type_allowed CHECK (
        target_type IN ('PRODUCT', 'PRODUCT_VARIANT', 'MARKETING_ITEM')
    ),
    CONSTRAINT staged_changes_status_allowed CHECK (
        status IN ('PENDING', 'APPLIED', 'REJECTED', 'EXPIRED')
    ),
    CONSTRAINT staged_changes_requested_by_type_allowed CHECK (
        requested_by_type IN ('AGENT', 'HUMAN')
    ),
    CONSTRAINT staged_changes_rationale_not_empty CHECK (char_length(btrim(rationale)) > 0),
    CONSTRAINT staged_changes_payload_object CHECK (jsonb_typeof(proposed_payload) = 'object'),
    CONSTRAINT staged_changes_base_version_positive CHECK (base_version IS NULL OR base_version > 0),
    CONSTRAINT staged_changes_target_required CHECK (
        target_id IS NOT NULL OR change_type IN ('PROMOTION_UPSERT', 'CAMPAIGN_UPSERT')
    ),
    CONSTRAINT staged_changes_update_requires_base_version CHECK (
        target_id IS NULL OR base_version IS NOT NULL
    )
);

CREATE INDEX staged_changes_merchant_status_idx
    ON staged_changes (merchant_id, status, created_at DESC);
CREATE INDEX staged_changes_expiry_idx ON staged_changes (status, expires_at);

CREATE TABLE marketing_items (
    id uuid PRIMARY KEY,
    merchant_id uuid NOT NULL REFERENCES merchants (id),
    kind text NOT NULL,
    name text NOT NULL,
    status text NOT NULL DEFAULT 'DRAFT',
    starts_at timestamptz,
    ends_at timestamptz,
    rule jsonb NOT NULL DEFAULT '{}'::jsonb,
    content jsonb NOT NULL DEFAULT '{}'::jsonb,
    version integer NOT NULL DEFAULT 1,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT marketing_items_kind_allowed CHECK (kind IN ('PROMOTION', 'CAMPAIGN')),
    CONSTRAINT marketing_items_status_allowed CHECK (
        status IN ('DRAFT', 'ACTIVE', 'ENDED', 'CANCELLED')
    ),
    CONSTRAINT marketing_items_name_not_empty CHECK (char_length(btrim(name)) > 0),
    CONSTRAINT marketing_items_version_positive CHECK (version > 0),
    CONSTRAINT marketing_items_rule_object CHECK (jsonb_typeof(rule) = 'object'),
    CONSTRAINT marketing_items_content_object CHECK (jsonb_typeof(content) = 'object'),
    CONSTRAINT marketing_items_time_range CHECK (
        starts_at IS NULL OR ends_at IS NULL OR ends_at > starts_at
    )
);

CREATE INDEX marketing_items_merchant_kind_status_idx
    ON marketing_items (merchant_id, kind, status);
