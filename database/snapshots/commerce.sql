--
-- PostgreSQL database dump
--

-- Dumped from database version 16.2
-- Dumped by pg_dump version 16.2

SET statement_timeout = 0;
SET lock_timeout = 0;
SET idle_in_transaction_session_timeout = 0;
SET client_encoding = 'UTF8';
SET standard_conforming_strings = on;
SELECT pg_catalog.set_config('search_path', '', false);
SET check_function_bodies = false;
SET xmloption = content;
SET client_min_messages = warning;
SET row_security = off;

SET default_tablespace = '';

SET default_table_access_method = heap;

--
-- Name: cart_items; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.cart_items (
    id uuid NOT NULL,
    customer_id uuid NOT NULL,
    merchant_id uuid NOT NULL,
    variant_id uuid NOT NULL,
    quantity integer NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT cart_items_quantity_positive CHECK ((quantity > 0))
);


--
-- Name: customers; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.customers (
    id uuid NOT NULL,
    merchant_id uuid NOT NULL,
    display_name text NOT NULL,
    locale text DEFAULT 'zh-CN'::text NOT NULL,
    timezone text DEFAULT 'Asia/Shanghai'::text NOT NULL,
    proactive_opt_in boolean DEFAULT false NOT NULL,
    proactive_opt_in_updated_at timestamp with time zone,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT customers_display_name_not_empty CHECK ((char_length(btrim(display_name)) > 0))
);


--
-- Name: events; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.events (
    event_id uuid NOT NULL,
    event_type text NOT NULL,
    schema_version integer DEFAULT 1 NOT NULL,
    occurred_at timestamp with time zone NOT NULL,
    merchant_id uuid,
    customer_id uuid,
    payload jsonb DEFAULT '{}'::jsonb NOT NULL,
    trace_id uuid,
    status text DEFAULT 'PENDING'::text NOT NULL,
    attempts integer DEFAULT 0 NOT NULL,
    available_at timestamp with time zone DEFAULT now() NOT NULL,
    published_at timestamp with time zone,
    last_error text,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT events_attempts_non_negative CHECK ((attempts >= 0)),
    CONSTRAINT events_event_type_not_empty CHECK ((char_length(btrim(event_type)) > 0)),
    CONSTRAINT events_payload_object CHECK ((jsonb_typeof(payload) = 'object'::text)),
    CONSTRAINT events_schema_version_positive CHECK ((schema_version > 0)),
    CONSTRAINT events_status_allowed CHECK ((status = ANY (ARRAY['PENDING'::text, 'PUBLISHED'::text, 'FAILED'::text])))
);


--
-- Name: flyway_schema_history; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.flyway_schema_history (
    installed_rank integer NOT NULL,
    version character varying(50),
    description character varying(200) NOT NULL,
    type character varying(20) NOT NULL,
    script character varying(1000) NOT NULL,
    checksum integer,
    installed_by character varying(100) NOT NULL,
    installed_on timestamp without time zone DEFAULT now() NOT NULL,
    execution_time integer NOT NULL,
    success boolean NOT NULL
);


--
-- Name: marketing_items; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.marketing_items (
    id uuid NOT NULL,
    merchant_id uuid NOT NULL,
    kind text NOT NULL,
    name text NOT NULL,
    status text DEFAULT 'DRAFT'::text NOT NULL,
    starts_at timestamp with time zone,
    ends_at timestamp with time zone,
    rule jsonb DEFAULT '{}'::jsonb NOT NULL,
    content jsonb DEFAULT '{}'::jsonb NOT NULL,
    version integer DEFAULT 1 NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT marketing_items_content_object CHECK ((jsonb_typeof(content) = 'object'::text)),
    CONSTRAINT marketing_items_kind_allowed CHECK ((kind = ANY (ARRAY['PROMOTION'::text, 'CAMPAIGN'::text]))),
    CONSTRAINT marketing_items_name_not_empty CHECK ((char_length(btrim(name)) > 0)),
    CONSTRAINT marketing_items_rule_object CHECK ((jsonb_typeof(rule) = 'object'::text)),
    CONSTRAINT marketing_items_status_allowed CHECK ((status = ANY (ARRAY['DRAFT'::text, 'ACTIVE'::text, 'ENDED'::text, 'CANCELLED'::text]))),
    CONSTRAINT marketing_items_time_range CHECK (((starts_at IS NULL) OR (ends_at IS NULL) OR (ends_at > starts_at))),
    CONSTRAINT marketing_items_version_positive CHECK ((version > 0))
);


--
-- Name: merchants; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.merchants (
    id uuid NOT NULL,
    name text NOT NULL,
    timezone text NOT NULL,
    currency text NOT NULL,
    policies jsonb DEFAULT '[]'::jsonb NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT merchants_currency_format CHECK ((currency ~ '^[A-Z]{3}$'::text)),
    CONSTRAINT merchants_name_not_empty CHECK ((char_length(btrim(name)) > 0)),
    CONSTRAINT merchants_policies_array CHECK ((jsonb_typeof(policies) = 'array'::text)),
    CONSTRAINT merchants_timezone_not_empty CHECK ((char_length(btrim(timezone)) > 0))
);


--
-- Name: orders; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.orders (
    id uuid NOT NULL,
    customer_id uuid NOT NULL,
    merchant_id uuid NOT NULL,
    status text NOT NULL,
    subtotal_minor bigint NOT NULL,
    discount_minor bigint DEFAULT 0 NOT NULL,
    total_minor bigint NOT NULL,
    currency text NOT NULL,
    items jsonb NOT NULL,
    idempotency_key text NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    confirmed_at timestamp with time zone,
    cancelled_at timestamp with time zone,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT orders_currency_format CHECK ((currency ~ '^[A-Z]{3}$'::text)),
    CONSTRAINT orders_discount_non_negative CHECK ((discount_minor >= 0)),
    CONSTRAINT orders_discount_within_subtotal CHECK ((discount_minor <= subtotal_minor)),
    CONSTRAINT orders_items_array CHECK ((jsonb_typeof(items) = 'array'::text)),
    CONSTRAINT orders_status_allowed CHECK ((status = ANY (ARRAY['CREATED'::text, 'CONFIRMED'::text, 'CANCELLED'::text]))),
    CONSTRAINT orders_subtotal_non_negative CHECK ((subtotal_minor >= 0)),
    CONSTRAINT orders_total_matches CHECK ((total_minor = (subtotal_minor - discount_minor))),
    CONSTRAINT orders_total_non_negative CHECK ((total_minor >= 0))
);


--
-- Name: product_variants; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.product_variants (
    id uuid NOT NULL,
    product_id uuid NOT NULL,
    sku text NOT NULL,
    title text NOT NULL,
    attributes jsonb DEFAULT '{}'::jsonb NOT NULL,
    price_minor bigint NOT NULL,
    currency text NOT NULL,
    available_qty integer DEFAULT 0 NOT NULL,
    safety_stock integer DEFAULT 0 NOT NULL,
    status text DEFAULT 'ACTIVE'::text NOT NULL,
    version integer DEFAULT 1 NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT product_variants_attributes_object CHECK ((jsonb_typeof(attributes) = 'object'::text)),
    CONSTRAINT product_variants_available_qty_non_negative CHECK ((available_qty >= 0)),
    CONSTRAINT product_variants_currency_format CHECK ((currency ~ '^[A-Z]{3}$'::text)),
    CONSTRAINT product_variants_price_non_negative CHECK ((price_minor >= 0)),
    CONSTRAINT product_variants_safety_stock_non_negative CHECK ((safety_stock >= 0)),
    CONSTRAINT product_variants_sku_not_empty CHECK ((char_length(btrim(sku)) > 0)),
    CONSTRAINT product_variants_status_allowed CHECK ((status = ANY (ARRAY['ACTIVE'::text, 'INACTIVE'::text]))),
    CONSTRAINT product_variants_title_not_empty CHECK ((char_length(btrim(title)) > 0)),
    CONSTRAINT product_variants_version_positive CHECK ((version > 0))
);


--
-- Name: products; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.products (
    id uuid NOT NULL,
    merchant_id uuid NOT NULL,
    title text NOT NULL,
    category text NOT NULL,
    description text DEFAULT ''::text NOT NULL,
    images jsonb DEFAULT '[]'::jsonb NOT NULL,
    attributes jsonb DEFAULT '{}'::jsonb NOT NULL,
    status text DEFAULT 'DRAFT'::text NOT NULL,
    version integer DEFAULT 1 NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT products_attributes_object CHECK ((jsonb_typeof(attributes) = 'object'::text)),
    CONSTRAINT products_category_not_empty CHECK ((char_length(btrim(category)) > 0)),
    CONSTRAINT products_images_array CHECK ((jsonb_typeof(images) = 'array'::text)),
    CONSTRAINT products_status_allowed CHECK ((status = ANY (ARRAY['DRAFT'::text, 'ACTIVE'::text, 'ARCHIVED'::text]))),
    CONSTRAINT products_title_not_empty CHECK ((char_length(btrim(title)) > 0)),
    CONSTRAINT products_version_positive CHECK ((version > 0))
);


--
-- Name: staged_changes; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.staged_changes (
    id uuid NOT NULL,
    merchant_id uuid NOT NULL,
    change_type text NOT NULL,
    target_type text NOT NULL,
    target_id uuid,
    proposed_payload jsonb NOT NULL,
    rationale text NOT NULL,
    status text DEFAULT 'PENDING'::text NOT NULL,
    requested_by_type text NOT NULL,
    requested_by_id uuid NOT NULL,
    idempotency_key text NOT NULL,
    base_version integer,
    decided_by uuid,
    decided_at timestamp with time zone,
    applied_at timestamp with time zone,
    decision_note text,
    expires_at timestamp with time zone,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT staged_changes_base_version_positive CHECK (((base_version IS NULL) OR (base_version > 0))),
    CONSTRAINT staged_changes_change_type_allowed CHECK ((change_type = ANY (ARRAY['PRODUCT_UPDATE'::text, 'VARIANT_PRICE_UPDATE'::text, 'INVENTORY_ADJUST'::text, 'PROMOTION_UPSERT'::text, 'CAMPAIGN_UPSERT'::text]))),
    CONSTRAINT staged_changes_payload_object CHECK ((jsonb_typeof(proposed_payload) = 'object'::text)),
    CONSTRAINT staged_changes_rationale_not_empty CHECK ((char_length(btrim(rationale)) > 0)),
    CONSTRAINT staged_changes_requested_by_type_allowed CHECK ((requested_by_type = ANY (ARRAY['AGENT'::text, 'HUMAN'::text]))),
    CONSTRAINT staged_changes_status_allowed CHECK ((status = ANY (ARRAY['PENDING'::text, 'APPLIED'::text, 'REJECTED'::text, 'EXPIRED'::text]))),
    CONSTRAINT staged_changes_target_required CHECK (((target_id IS NOT NULL) OR (change_type = ANY (ARRAY['PROMOTION_UPSERT'::text, 'CAMPAIGN_UPSERT'::text])))),
    CONSTRAINT staged_changes_target_type_allowed CHECK ((target_type = ANY (ARRAY['PRODUCT'::text, 'PRODUCT_VARIANT'::text, 'MARKETING_ITEM'::text]))),
    CONSTRAINT staged_changes_update_requires_base_version CHECK (((target_id IS NULL) OR (base_version IS NOT NULL)))
);


--
-- Data for Name: cart_items; Type: TABLE DATA; Schema: public; Owner: -
--

COPY public.cart_items (id, customer_id, merchant_id, variant_id, quantity, created_at, updated_at) FROM stdin;
30000000-0000-4000-8000-000000000001	00000000-0000-0000-0000-000000000001	00000000-0000-0000-0000-000000000002	20000000-0000-4000-8000-000000000001	1	2026-12-22 12:58:32+08	2026-12-22 13:03:32+08
\.


--
-- Data for Name: customers; Type: TABLE DATA; Schema: public; Owner: -
--

COPY public.customers (id, merchant_id, display_name, locale, timezone, proactive_opt_in, proactive_opt_in_updated_at, created_at, updated_at) FROM stdin;
00000000-0000-0000-0000-000000000001	00000000-0000-0000-0000-000000000002	林小满	zh-CN	Asia/Shanghai	t	2026-12-11 14:58:32+08	2026-11-12 14:58:32+08	2026-12-11 14:58:32+08
00000000-0000-0000-0000-000000000011	00000000-0000-0000-0000-000000000002	周予安	zh-CN	Asia/Shanghai	f	\N	2026-12-02 14:58:32+08	2026-12-02 14:58:32+08
\.


--
-- Data for Name: events; Type: TABLE DATA; Schema: public; Owner: -
--

COPY public.events (event_id, event_type, schema_version, occurred_at, merchant_id, customer_id, payload, trace_id, status, attempts, available_at, published_at, last_error, created_at, updated_at) FROM stdin;
60000000-0000-4000-8000-000000000001	behavior.event.recorded	1	2026-12-22 12:08:32+08	00000000-0000-0000-0000-000000000002	00000000-0000-0000-0000-000000000001	{"eventType": "product_viewed", "productId": "10000000-0000-4000-8000-000000000001", "sessionId": "61000000-0000-4000-8000-000000000001", "variantId": "20000000-0000-4000-8000-000000000001", "occurredAt": "2026-12-22T04:08:32Z", "properties": {"source": "seed"}}	\N	PUBLISHED	1	2026-12-22 12:08:32+08	2026-12-22 12:08:37+08	\N	2026-12-22 12:08:32+08	2026-12-22 12:08:37+08
60000000-0000-4000-8000-000000000002	price.changed	1	2026-12-21 14:58:32+08	00000000-0000-0000-0000-000000000002	\N	{"currency": "CNY", "variantId": "20000000-0000-4000-8000-000000000001", "merchantId": "00000000-0000-0000-0000-000000000002", "occurredAt": "2026-12-21T06:58:32Z", "newPriceMinor": 159900, "oldPriceMinor": 169900}	\N	PUBLISHED	1	2026-12-21 14:58:32+08	2026-12-21 14:58:37+08	\N	2026-12-21 14:58:32+08	2026-12-21 14:58:37+08
60000000-0000-4000-8000-000000000003	inventory.level.changed	1	2026-12-22 12:58:32+08	00000000-0000-0000-0000-000000000002	\N	{"reason": "ORDER_DEDUCTION", "variantId": "20000000-0000-4000-8000-000000000001", "merchantId": "00000000-0000-0000-0000-000000000002", "occurredAt": "2026-12-22T04:58:32Z", "previousQty": 10, "safetyStock": 5, "availableQty": 4}	\N	PUBLISHED	1	2026-12-22 12:58:32+08	2026-12-22 12:58:37+08	\N	2026-12-22 12:58:32+08	2026-12-22 12:58:37+08
60000000-0000-4000-8000-000000000004	order.placed	1	2026-12-19 14:58:32+08	00000000-0000-0000-0000-000000000002	00000000-0000-0000-0000-000000000001	{"orderId": "40000000-0000-4000-8000-000000000002", "currency": "CNY", "customerId": "00000000-0000-0000-0000-000000000001", "merchantId": "00000000-0000-0000-0000-000000000002", "occurredAt": "2026-12-19T06:58:32Z", "totalMinor": 37800}	\N	PUBLISHED	1	2026-12-19 14:58:32+08	2026-12-19 14:58:37+08	\N	2026-12-19 14:58:32+08	2026-12-19 14:58:37+08
60000000-0000-4000-8000-000000000005	promotion.activated	1	2026-12-22 02:58:32+08	00000000-0000-0000-0000-000000000002	\N	{"name": "周末满 300 减 30", "endsAt": "2026-12-27T06:58:32Z", "startsAt": "2026-12-21T18:58:32Z", "merchantId": "00000000-0000-0000-0000-000000000002", "occurredAt": "2026-12-21T18:58:32Z", "promotionId": "80000000-0000-4000-8000-000000000001"}	\N	PUBLISHED	1	2026-12-22 02:58:32+08	2026-12-22 02:58:37+08	\N	2026-12-22 02:58:32+08	2026-12-22 02:58:37+08
60000000-0000-4000-8000-000000000006	customer.consent.updated	1	2026-12-11 14:58:32+08	00000000-0000-0000-0000-000000000002	00000000-0000-0000-0000-000000000001	{"channel": "in_app", "granted": true, "purpose": "proactive_outreach", "updatedAt": "2026-12-11T06:58:32Z", "customerId": "00000000-0000-0000-0000-000000000001"}	\N	PUBLISHED	1	2026-12-11 14:58:32+08	2026-12-11 14:58:37+08	\N	2026-12-11 14:58:32+08	2026-12-11 14:58:37+08
\.


--
-- Data for Name: flyway_schema_history; Type: TABLE DATA; Schema: public; Owner: -
--

COPY public.flyway_schema_history (installed_rank, version, description, type, script, checksum, installed_by, installed_on, execution_time, success) FROM stdin;
1	1	commerce core	SQL	V1__commerce_core.sql	1792717940	postgres	2026-12-22 14:58:31.896509	97	t
\.


--
-- Data for Name: marketing_items; Type: TABLE DATA; Schema: public; Owner: -
--

COPY public.marketing_items (id, merchant_id, kind, name, status, starts_at, ends_at, rule, content, version, created_at, updated_at) FROM stdin;
80000000-0000-4000-8000-000000000001	00000000-0000-0000-0000-000000000002	PROMOTION	周末满 300 减 30	ACTIVE	2026-12-22 02:58:32+08	2026-12-27 14:58:32+08	{"type": "FIXED_AMOUNT_OFF", "amountOffMinor": 3000, "minSubtotalMinor": 30000}	{"title": "周末满 300 减 30", "description": "活动期间，单笔订单满 300 元立减 30 元。"}	1	2026-12-21 14:58:32+08	2026-12-22 02:58:32+08
80000000-0000-4000-8000-000000000002	00000000-0000-0000-0000-000000000002	CAMPAIGN	冬日焕新季	ACTIVE	2026-12-22 02:58:32+08	2027-01-05 14:58:32+08	{}	{"body": "精选家居与厨房好物，陪你过一个温暖的冬天。", "ctaLabel": "去逛逛", "headline": "冬日焕新季"}	1	2026-12-21 14:58:32+08	2026-12-22 02:58:32+08
\.


--
-- Data for Name: merchants; Type: TABLE DATA; Schema: public; Owner: -
--

COPY public.merchants (id, name, timezone, currency, policies, created_at, updated_at) FROM stdin;
00000000-0000-0000-0000-000000000002	拾光优选生活馆	Asia/Shanghai	CNY	[{"body": "标准配送 3-5 个工作日送达；订单满 199 元免运费。", "type": "shipping", "title": "配送说明"}, {"body": "签收后 7 天内可申请无理由退换，商品需保持完好。", "type": "returns", "title": "退换货政策"}, {"body": "商品价格和优惠以结算页为准。", "type": "price_match", "title": "价格说明"}]	2026-10-23 14:58:32+08	2026-12-17 14:58:32+08
\.


--
-- Data for Name: orders; Type: TABLE DATA; Schema: public; Owner: -
--

COPY public.orders (id, customer_id, merchant_id, status, subtotal_minor, discount_minor, total_minor, currency, items, idempotency_key, created_at, confirmed_at, cancelled_at, updated_at) FROM stdin;
40000000-0000-4000-8000-000000000001	00000000-0000-0000-0000-000000000001	00000000-0000-0000-0000-000000000002	CONFIRMED	42800	0	42800	CNY	[{"sku": "SG-LMP-001-WHT", "currency": "CNY", "imageKey": "products/desk-lamp.webp", "quantity": 1, "productId": "10000000-0000-4000-8000-000000000003", "variantId": "20000000-0000-4000-8000-000000000003", "productTitle": "拾光 Select 无线充电护眼台灯", "variantTitle": "暖光白", "lineTotalMinor": 26900, "unitPriceMinor": 26900}, {"sku": "SG-TOY-001", "currency": "CNY", "imageKey": "products/wooden-blocks.webp", "quantity": 1, "productId": "10000000-0000-4000-8000-000000000004", "variantId": "20000000-0000-4000-8000-000000000005", "productTitle": "拾光 Playroom 原木积木套装（54 片）", "variantTitle": "54 片原木色", "lineTotalMinor": 15900, "unitPriceMinor": 15900}]	seed-order-0001	2026-12-14 14:58:32+08	2026-12-14 14:58:32+08	\N	2026-12-14 14:58:32+08
40000000-0000-4000-8000-000000000002	00000000-0000-0000-0000-000000000001	00000000-0000-0000-0000-000000000002	CONFIRMED	37800	0	37800	CNY	[{"sku": "SG-PET-001-L", "currency": "CNY", "imageKey": "products/dog-bed.webp", "quantity": 1, "productId": "10000000-0000-4000-8000-000000000006", "variantId": "20000000-0000-4000-8000-000000000007", "productTitle": "拾光 Paws 记忆棉护脊狗床（大号）", "variantTitle": "大号 · 灰色", "lineTotalMinor": 29900, "unitPriceMinor": 29900}, {"sku": "SG-PUZ-002", "currency": "CNY", "imageKey": "products/meadow-puzzle.webp", "quantity": 1, "productId": "10000000-0000-4000-8000-000000000008", "variantId": "20000000-0000-4000-8000-000000000009", "productTitle": "拾光 Makers 草原拼图（300 片）", "variantTitle": "300 片", "lineTotalMinor": 7900, "unitPriceMinor": 7900}]	seed-order-0002	2026-12-19 14:58:32+08	2026-12-19 14:58:32+08	\N	2026-12-19 14:58:32+08
40000000-0000-4000-8000-000000000003	00000000-0000-0000-0000-000000000011	00000000-0000-0000-0000-000000000002	CONFIRMED	56800	0	56800	CNY	[{"sku": "SG-AQU-001", "currency": "CNY", "imageKey": "products/aquarium-kit.webp", "quantity": 1, "productId": "10000000-0000-4000-8000-000000000007", "variantId": "20000000-0000-4000-8000-000000000008", "productTitle": "拾光 Paws 桌面生态鱼缸入门套装", "variantTitle": "10 加仑入门套装", "lineTotalMinor": 49900, "unitPriceMinor": 49900}, {"sku": "SG-DEC-001", "currency": "CNY", "imageKey": "products/solar-posters.webp", "quantity": 1, "productId": "10000000-0000-4000-8000-000000000009", "variantId": "20000000-0000-4000-8000-000000000010", "productTitle": "拾光 Playroom 太阳系科普海报套装（4 张）", "variantTitle": "4 张套装", "lineTotalMinor": 6900, "unitPriceMinor": 6900}]	seed-order-0003	2026-12-21 14:58:32+08	2026-12-21 14:58:32+08	\N	2026-12-21 14:58:32+08
\.


--
-- Data for Name: product_variants; Type: TABLE DATA; Schema: public; Owner: -
--

COPY public.product_variants (id, product_id, sku, title, attributes, price_minor, currency, available_qty, safety_stock, status, version, created_at, updated_at) FROM stdin;
20000000-0000-4000-8000-000000000001	10000000-0000-4000-8000-000000000001	SG-COF-001	哑光黑 · 15 巴	{"color": "哑光黑", "pressureBar": 15}	159900	CNY	4	5	ACTIVE	1	2026-11-22 14:58:32+08	2026-12-20 14:58:32+08
20000000-0000-4000-8000-000000000002	10000000-0000-4000-8000-000000000002	SG-CAM-001	黑色 · 1080P	{"color": "黑色", "resolution": "1080P"}	39900	CNY	0	5	ACTIVE	1	2026-11-22 14:58:32+08	2026-12-20 14:58:32+08
20000000-0000-4000-8000-000000000003	10000000-0000-4000-8000-000000000003	SG-LMP-001-WHT	暖光白	{"color": "暖光白"}	26900	CNY	18	5	ACTIVE	2	2026-11-22 14:58:32+08	2026-12-13 14:58:32+08
20000000-0000-4000-8000-000000000004	10000000-0000-4000-8000-000000000003	SG-LMP-001-BLK	曜石黑	{"color": "曜石黑"}	27900	CNY	2	5	ACTIVE	1	2026-11-22 14:58:32+08	2026-12-20 14:58:32+08
20000000-0000-4000-8000-000000000005	10000000-0000-4000-8000-000000000004	SG-TOY-001	54 片原木色	{"color": "原木色", "pieces": 54}	15900	CNY	35	8	ACTIVE	1	2026-11-22 14:58:32+08	2026-12-20 14:58:32+08
20000000-0000-4000-8000-000000000006	10000000-0000-4000-8000-000000000005	SG-PUZ-001	1000 片	{"theme": "国家公园", "pieces": 1000}	12900	CNY	12	5	ACTIVE	1	2026-11-22 14:58:32+08	2026-12-20 14:58:32+08
20000000-0000-4000-8000-000000000007	10000000-0000-4000-8000-000000000006	SG-PET-001-L	大号 · 灰色	{"size": "大号", "color": "灰色"}	29900	CNY	3	5	ACTIVE	1	2026-11-22 14:58:32+08	2026-12-20 14:58:32+08
20000000-0000-4000-8000-000000000008	10000000-0000-4000-8000-000000000007	SG-AQU-001	10 加仑入门套装	{"capacityGallon": 10}	49900	CNY	4	5	ACTIVE	1	2026-11-22 14:58:32+08	2026-12-20 14:58:32+08
20000000-0000-4000-8000-000000000009	10000000-0000-4000-8000-000000000008	SG-PUZ-002	300 片	{"theme": "草原", "pieces": 300}	7900	CNY	25	5	ACTIVE	1	2026-11-22 14:58:32+08	2026-12-20 14:58:32+08
20000000-0000-4000-8000-000000000010	10000000-0000-4000-8000-000000000009	SG-DEC-001	4 张套装	{"count": 4}	6900	CNY	40	8	ACTIVE	1	2026-11-22 14:58:32+08	2026-12-20 14:58:32+08
20000000-0000-4000-8000-000000000011	10000000-0000-4000-8000-000000000010	SG-ART-001-S	30 × 40 cm · 无框	{"size": "30 × 40 cm", "frame": "无框"}	12900	CNY	20	5	ACTIVE	1	2026-11-22 14:58:32+08	2026-12-20 14:58:32+08
20000000-0000-4000-8000-000000000012	10000000-0000-4000-8000-000000000010	SG-ART-001-L	50 × 70 cm · 无框	{"size": "50 × 70 cm", "frame": "无框"}	19900	CNY	6	3	ACTIVE	1	2026-11-22 14:58:32+08	2026-12-20 14:58:32+08
20000000-0000-4000-8000-000000000013	10000000-0000-4000-8000-000000000011	SG-ART-002-S	30 × 40 cm · 无框	{"size": "30 × 40 cm", "frame": "无框"}	13900	CNY	16	5	ACTIVE	1	2026-11-22 14:58:32+08	2026-12-20 14:58:32+08
20000000-0000-4000-8000-000000000014	10000000-0000-4000-8000-000000000011	SG-ART-002-L	50 × 70 cm · 无框	{"size": "50 × 70 cm", "frame": "无框"}	20900	CNY	4	3	ACTIVE	1	2026-11-22 14:58:32+08	2026-12-20 14:58:32+08
20000000-0000-4000-8000-000000000015	10000000-0000-4000-8000-000000000012	SG-ART-003-S	30 × 40 cm · 无框	{"size": "30 × 40 cm", "frame": "无框"}	11900	CNY	24	5	ACTIVE	1	2026-11-22 14:58:32+08	2026-12-20 14:58:32+08
20000000-0000-4000-8000-000000000016	10000000-0000-4000-8000-000000000012	SG-ART-003-L	50 × 70 cm · 无框	{"size": "50 × 70 cm", "frame": "无框"}	18900	CNY	10	4	ACTIVE	1	2026-11-22 14:58:32+08	2026-12-20 14:58:32+08
20000000-0000-4000-8000-000000000017	10000000-0000-4000-8000-000000000013	SG-LMP-002	紫藤花 · 暖光	{"color": "紫藤花", "lightColor": "暖光"}	89900	CNY	6	3	ACTIVE	1	2026-11-22 14:58:32+08	2026-12-20 14:58:32+08
20000000-0000-4000-8000-000000000018	10000000-0000-4000-8000-000000000014	SG-MUG-001	曜黑 · 420ml	{"color": "曜黑", "capacityMl": 420}	9900	CNY	30	8	ACTIVE	1	2026-11-22 14:58:32+08	2026-12-20 14:58:32+08
20000000-0000-4000-8000-000000000019	10000000-0000-4000-8000-000000000015	SG-POT-001	复古银 · 800ml	{"color": "复古银", "capacityMl": 800}	69900	CNY	5	3	ACTIVE	1	2026-11-22 14:58:32+08	2026-12-20 14:58:32+08
20000000-0000-4000-8000-000000000020	10000000-0000-4000-8000-000000000016	SG-CSH-001-45	45 × 45 cm	{"size": "45 × 45 cm"}	15900	CNY	14	4	ACTIVE	1	2026-11-22 14:58:32+08	2026-12-20 14:58:32+08
20000000-0000-4000-8000-000000000021	10000000-0000-4000-8000-000000000016	SG-CSH-001-55	55 × 55 cm	{"size": "55 × 55 cm"}	18900	CNY	6	3	ACTIVE	1	2026-11-22 14:58:32+08	2026-12-20 14:58:32+08
20000000-0000-4000-8000-000000000022	10000000-0000-4000-8000-000000000017	SG-VAS-001	青瓷绿 · 高 28 cm	{"color": "青瓷绿", "heightCm": 28}	26900	CNY	9	4	ACTIVE	1	2026-11-22 14:58:32+08	2026-12-20 14:58:32+08
\.


--
-- Data for Name: products; Type: TABLE DATA; Schema: public; Owner: -
--

COPY public.products (id, merchant_id, title, category, description, images, attributes, status, version, created_at, updated_at) FROM stdin;
10000000-0000-4000-8000-000000000001	00000000-0000-0000-0000-000000000002	拾光 Signature 意式半自动咖啡机	厨房电器	15 巴泵压与蒸汽棒，在家也能做出稳定浓缩和绵密奶泡；1.8L 水箱适合日常家庭使用。	[{"alt": "意式半自动咖啡机", "key": "products/coffee-machine.webp", "width": 682, "height": 512}]	{"brand": "拾光", "color": "哑光黑", "steamWand": true, "pressureBar": 15, "waterTankMl": 1800}	ACTIVE	1	2026-11-22 14:58:32+08	2026-12-20 14:58:32+08
10000000-0000-4000-8000-000000000002	00000000-0000-0000-0000-000000000002	拾光 Select 1080P 自动追踪摄像头	数码配件	1080P 高清画质与自动追踪，视频会议和直播都清晰稳定；内置双麦克风。	[{"alt": "1080P 自动追踪摄像头", "key": "products/webcam.webp", "width": 800, "height": 600}]	{"brand": "拾光", "color": "黑色", "microphone": true, "resolution": "1080P", "autoFraming": true}	ACTIVE	1	2026-11-22 14:58:32+08	2026-12-20 14:58:32+08
10000000-0000-4000-8000-000000000003	00000000-0000-0000-0000-000000000002	拾光 Select 无线充电护眼台灯	家居照明	无频闪护眼照明，支持无线充电，适合书桌与床头使用。	[{"alt": "无线充电护眼台灯", "key": "products/desk-lamp.webp", "width": 683, "height": 910}]	{"cri": "Ra95", "brand": "拾光", "colorTemperature": "3000K-5000K", "wirelessCharging": true}	ACTIVE	1	2026-11-22 14:58:32+08	2026-12-20 14:58:32+08
10000000-0000-4000-8000-000000000004	00000000-0000-0000-0000-000000000002	拾光 Playroom 原木积木套装（54 片）	儿童玩具	54 片榉木积木，圆角打磨，适合亲子搭建和早期空间启蒙。	[{"alt": "原木积木套装", "key": "products/wooden-blocks.webp", "width": 800, "height": 600}]	{"age": "3 岁以上", "brand": "拾光", "pieces": 54, "material": "榉木"}	ACTIVE	1	2026-11-22 14:58:32+08	2026-12-20 14:58:32+08
10000000-0000-4000-8000-000000000005	00000000-0000-0000-0000-000000000002	拾光 Playroom 国家公园拼图（1000 片）	拼图益智	1000 片国家公园主题拼图，适合周末专注放松，成品适合装裱。	[{"alt": "国家公园主题拼图", "key": "products/national-parks-puzzle.webp", "width": 800, "height": 600}]	{"brand": "拾光", "theme": "国家公园", "pieces": 1000, "finishedSize": "68 × 48 cm"}	ACTIVE	1	2026-11-22 14:58:32+08	2026-12-20 14:58:32+08
10000000-0000-4000-8000-000000000006	00000000-0000-0000-0000-000000000002	拾光 Paws 记忆棉护脊狗床（大号）	宠物用品	高密度记忆棉支撑关节，可拆洗外套方便日常清洁；大号适合中大型犬。	[{"alt": "宠物记忆棉狗床", "key": "products/dog-bed.webp", "width": 800, "height": 600}]	{"size": "大号", "brand": "拾光", "material": "记忆棉", "removableCover": true}	ACTIVE	1	2026-11-22 14:58:32+08	2026-12-20 14:58:32+08
10000000-0000-4000-8000-000000000007	00000000-0000-0000-0000-000000000002	拾光 Paws 桌面生态鱼缸入门套装	水族用品	包含鱼缸、过滤器和 LED 灯，入门即可布置桌面水景。	[{"alt": "桌面生态鱼缸", "key": "products/aquarium-kit.webp", "width": 767, "height": 1023}]	{"brand": "拾光", "includes": "鱼缸、过滤器、LED 灯", "capacityGallon": 10}	ACTIVE	1	2026-11-22 14:58:32+08	2026-12-20 14:58:32+08
10000000-0000-4000-8000-000000000008	00000000-0000-0000-0000-000000000002	拾光 Makers 草原拼图（300 片）	拼图益智	300 片草原主题拼图，难度适中，适合亲子共同完成。	[{"alt": "草原主题拼图", "key": "products/meadow-puzzle.webp", "width": 800, "height": 600}]	{"brand": "拾光", "theme": "草原", "pieces": 300, "finishedSize": "38 × 27 cm"}	ACTIVE	1	2026-11-22 14:58:32+08	2026-12-20 14:58:32+08
10000000-0000-4000-8000-000000000009	00000000-0000-0000-0000-000000000002	拾光 Playroom 太阳系科普海报套装（4 张）	儿童科普	4 张复古风格太阳系海报，适合儿童房和书房装饰，也能做天文启蒙。	[{"alt": "太阳系科普海报", "key": "products/solar-posters.webp", "width": 765, "height": 1020}]	{"size": "42 × 30 cm", "brand": "拾光", "count": 4, "theme": "太阳系"}	ACTIVE	1	2026-11-22 14:58:32+08	2026-12-20 14:58:32+08
10000000-0000-4000-8000-000000000010	00000000-0000-0000-0000-000000000002	拾光 Gallery 莫奈《睡莲》装饰画	装饰画	莫奈晚年的《睡莲》以柔和笔触捕捉水面光影；无酸艺术纸微喷，适合客厅与书房。	[{"alt": "莫奈《睡莲》装饰画", "key": "products/monet-water-lilies.webp", "width": 900, "height": 419}]	{"year": "c. 1915–26", "brand": "拾光", "artist": "Claude Monet", "medium": "无酸艺术纸微喷", "artwork": "Water Lilies (Agapanthus)", "collection": "Gallery", "orientation": "横向", "frameIncluded": false}	ACTIVE	1	2026-11-22 14:58:32+08	2026-12-20 14:58:32+08
10000000-0000-4000-8000-000000000011	00000000-0000-0000-0000-000000000002	拾光 Gallery 梵高《两棵白杨树》装饰画	装饰画	《两棵白杨树》以明亮而流动的笔触描绘圣雷米近郊的景色；适合作为空间视觉焦点。	[{"alt": "梵高《两棵白杨树》装饰画", "key": "products/van-gogh-poplars.webp", "width": 673, "height": 900}]	{"year": "1889", "brand": "拾光", "artist": "Vincent van Gogh", "medium": "无酸艺术纸微喷", "artwork": "Two Poplars in the Alpilles near Saint-Rémy", "collection": "Gallery", "orientation": "竖向", "frameIncluded": false}	ACTIVE	1	2026-11-22 14:58:32+08	2026-12-20 14:58:32+08
10000000-0000-4000-8000-000000000012	00000000-0000-0000-0000-000000000002	拾光 Gallery 葛饰北斋《凯风快晴》装饰画	装饰画	《富岳三十六景》中的“凯风快晴”以赤富士与盛夏积云构成明快画面，为空间添一份东方浮世绘气质。	[{"alt": "葛饰北斋《凯风快晴》装饰画", "key": "products/hokusai-fuji.webp", "width": 900, "height": 617}]	{"year": "early 1830s", "brand": "拾光", "artist": "Katsushika Hokusai", "medium": "无酸艺术纸微喷", "artwork": "South Wind, Clear Sky", "collection": "Gallery", "orientation": "横向", "frameIncluded": false}	ACTIVE	1	2026-11-22 14:58:32+08	2026-12-20 14:58:32+08
10000000-0000-4000-8000-000000000013	00000000-0000-0000-0000-000000000002	拾光 Select 紫藤花彩玻台灯	家居照明	紫藤花冠造型的彩色玻璃灯罩，点亮后呈现蓝紫与暖黄交织的光影，适合书房、卧室和玄关。	[{"alt": "紫藤花彩色玻璃台灯", "key": "products/wisteria-lamp.webp", "width": 688, "height": 900}]	{"brand": "拾光", "finish": "复古铜", "heightCm": 43, "material": "彩色玻璃 · 金属灯座", "collection": "Select", "diameterCm": 27, "lightColor": "暖光"}	ACTIVE	1	2026-11-22 14:58:32+08	2026-12-20 14:58:32+08
10000000-0000-4000-8000-000000000014	00000000-0000-0000-0000-000000000002	拾光 Select 曜黑陶瓷马克杯	厨房器皿	曜黑釉面搭配横向刻线，握感厚实；420ml 容量适合咖啡、茶和日常饮水。	[{"alt": "曜黑陶瓷马克杯", "key": "products/ceramic-mug.webp", "width": 900, "height": 723}]	{"brand": "拾光", "color": "曜黑", "material": "陶瓷", "capacityMl": 420, "collection": "Select", "dishwasherSafe": true}	ACTIVE	1	2026-11-22 14:58:32+08	2026-12-20 14:58:32+08
10000000-0000-4000-8000-000000000015	00000000-0000-0000-0000-000000000002	拾光 Select 复古银质咖啡壶	厨房器具	壶身修长、手柄温润，复古银质外观适合手冲咖啡和下午茶，也可作为餐边柜摆件。	[{"alt": "复古银质咖啡壶", "key": "products/silver-coffee-pot.webp", "width": 790, "height": 900}]	{"brand": "拾光", "style": "复古", "material": "银质外观 · 木质手柄", "capacityMl": 800, "collection": "Select"}	ACTIVE	1	2026-11-22 14:58:32+08	2026-12-20 14:58:32+08
10000000-0000-4000-8000-000000000016	00000000-0000-0000-0000-000000000002	拾光 Select 波斯纹样丝绒抱枕套	家居软装	酒红底色配金色花纹，丝绒面料触感柔软；拉链开合，方便拆洗。	[{"alt": "波斯纹样丝绒抱枕套", "key": "products/velvet-cushion.webp", "width": 483, "height": 900}]	{"brand": "拾光", "color": "酒红", "pattern": "波斯纹样", "material": "丝绒", "collection": "Select"}	ACTIVE	1	2026-11-22 14:58:32+08	2026-12-20 14:58:32+08
10000000-0000-4000-8000-000000000017	00000000-0000-0000-0000-000000000002	拾光 Select 青瓷双耳花瓶	家居装饰	青釉温润，双耳造型取自传统器形；适合插放干花与枝材，也可单独陈列。	[{"alt": "青瓷双耳花瓶", "key": "products/celadon-vase.webp", "width": 599, "height": 893}]	{"brand": "拾光", "color": "青绿", "heightCm": 28, "material": "青瓷", "collection": "Select"}	ACTIVE	1	2026-11-22 14:58:32+08	2026-12-20 14:58:32+08
\.


--
-- Data for Name: staged_changes; Type: TABLE DATA; Schema: public; Owner: -
--

COPY public.staged_changes (id, merchant_id, change_type, target_type, target_id, proposed_payload, rationale, status, requested_by_type, requested_by_id, idempotency_key, base_version, decided_by, decided_at, applied_at, decision_note, expires_at, created_at, updated_at) FROM stdin;
50000000-0000-4000-8000-000000000001	00000000-0000-0000-0000-000000000002	INVENTORY_ADJUST	PRODUCT_VARIANT	20000000-0000-4000-8000-000000000001	{"availableQty": 20}	近 7 天咖啡机销量增长，当前库存低于安全库存，建议补货至 20 件。	PENDING	AGENT	70000000-0000-4000-8000-000000000002	seed-change-restock-coffee	1	\N	\N	\N	\N	2026-12-24 14:58:32+08	2026-12-22 14:13:32+08	2026-12-22 14:13:32+08
50000000-0000-4000-8000-000000000002	00000000-0000-0000-0000-000000000002	VARIANT_PRICE_UPDATE	PRODUCT_VARIANT	20000000-0000-4000-8000-000000000003	{"currency": "CNY", "priceMinor": 26900}	台灯参与本周家居焕新活动，建议调整到 269 元。	APPLIED	HUMAN	00000000-0000-0000-0000-000000000002	seed-change-lamp-price	1	00000000-0000-0000-0000-000000000002	2026-12-13 14:58:32+08	2026-12-13 14:58:32+08	同意，按活动价执行。	2026-12-20 14:58:32+08	2026-12-12 14:58:32+08	2026-12-13 14:58:32+08
\.


--
-- Name: cart_items cart_items_customer_variant_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.cart_items
    ADD CONSTRAINT cart_items_customer_variant_key UNIQUE (customer_id, variant_id);


--
-- Name: cart_items cart_items_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.cart_items
    ADD CONSTRAINT cart_items_pkey PRIMARY KEY (id);


--
-- Name: customers customers_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.customers
    ADD CONSTRAINT customers_pkey PRIMARY KEY (id);


--
-- Name: events events_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.events
    ADD CONSTRAINT events_pkey PRIMARY KEY (event_id);


--
-- Name: flyway_schema_history flyway_schema_history_pk; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.flyway_schema_history
    ADD CONSTRAINT flyway_schema_history_pk PRIMARY KEY (installed_rank);


--
-- Name: marketing_items marketing_items_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.marketing_items
    ADD CONSTRAINT marketing_items_pkey PRIMARY KEY (id);


--
-- Name: merchants merchants_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.merchants
    ADD CONSTRAINT merchants_pkey PRIMARY KEY (id);


--
-- Name: orders orders_idempotency_key_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.orders
    ADD CONSTRAINT orders_idempotency_key_key UNIQUE (idempotency_key);


--
-- Name: orders orders_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.orders
    ADD CONSTRAINT orders_pkey PRIMARY KEY (id);


--
-- Name: product_variants product_variants_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.product_variants
    ADD CONSTRAINT product_variants_pkey PRIMARY KEY (id);


--
-- Name: product_variants product_variants_sku_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.product_variants
    ADD CONSTRAINT product_variants_sku_key UNIQUE (sku);


--
-- Name: products products_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.products
    ADD CONSTRAINT products_pkey PRIMARY KEY (id);


--
-- Name: staged_changes staged_changes_idempotency_key_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.staged_changes
    ADD CONSTRAINT staged_changes_idempotency_key_key UNIQUE (idempotency_key);


--
-- Name: staged_changes staged_changes_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.staged_changes
    ADD CONSTRAINT staged_changes_pkey PRIMARY KEY (id);


--
-- Name: cart_items_customer_merchant_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX cart_items_customer_merchant_idx ON public.cart_items USING btree (customer_id, merchant_id);


--
-- Name: customers_merchant_id_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX customers_merchant_id_idx ON public.customers USING btree (merchant_id);


--
-- Name: events_pending_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX events_pending_idx ON public.events USING btree (status, available_at);


--
-- Name: events_type_occurred_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX events_type_occurred_idx ON public.events USING btree (event_type, occurred_at DESC);


--
-- Name: flyway_schema_history_s_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX flyway_schema_history_s_idx ON public.flyway_schema_history USING btree (success);


--
-- Name: marketing_items_merchant_kind_status_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX marketing_items_merchant_kind_status_idx ON public.marketing_items USING btree (merchant_id, kind, status);


--
-- Name: orders_customer_created_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX orders_customer_created_idx ON public.orders USING btree (customer_id, created_at DESC);


--
-- Name: orders_merchant_created_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX orders_merchant_created_idx ON public.orders USING btree (merchant_id, created_at DESC);


--
-- Name: product_variants_product_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX product_variants_product_idx ON public.product_variants USING btree (product_id);


--
-- Name: products_category_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX products_category_idx ON public.products USING btree (category);


--
-- Name: products_merchant_status_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX products_merchant_status_idx ON public.products USING btree (merchant_id, status);


--
-- Name: staged_changes_expiry_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX staged_changes_expiry_idx ON public.staged_changes USING btree (status, expires_at);


--
-- Name: staged_changes_merchant_status_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX staged_changes_merchant_status_idx ON public.staged_changes USING btree (merchant_id, status, created_at DESC);


--
-- Name: cart_items cart_items_customer_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.cart_items
    ADD CONSTRAINT cart_items_customer_id_fkey FOREIGN KEY (customer_id) REFERENCES public.customers(id) ON DELETE CASCADE;


--
-- Name: cart_items cart_items_merchant_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.cart_items
    ADD CONSTRAINT cart_items_merchant_id_fkey FOREIGN KEY (merchant_id) REFERENCES public.merchants(id);


--
-- Name: cart_items cart_items_variant_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.cart_items
    ADD CONSTRAINT cart_items_variant_id_fkey FOREIGN KEY (variant_id) REFERENCES public.product_variants(id) ON DELETE CASCADE;


--
-- Name: customers customers_merchant_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.customers
    ADD CONSTRAINT customers_merchant_id_fkey FOREIGN KEY (merchant_id) REFERENCES public.merchants(id);


--
-- Name: events events_customer_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.events
    ADD CONSTRAINT events_customer_id_fkey FOREIGN KEY (customer_id) REFERENCES public.customers(id);


--
-- Name: events events_merchant_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.events
    ADD CONSTRAINT events_merchant_id_fkey FOREIGN KEY (merchant_id) REFERENCES public.merchants(id);


--
-- Name: marketing_items marketing_items_merchant_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.marketing_items
    ADD CONSTRAINT marketing_items_merchant_id_fkey FOREIGN KEY (merchant_id) REFERENCES public.merchants(id);


--
-- Name: orders orders_customer_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.orders
    ADD CONSTRAINT orders_customer_id_fkey FOREIGN KEY (customer_id) REFERENCES public.customers(id);


--
-- Name: orders orders_merchant_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.orders
    ADD CONSTRAINT orders_merchant_id_fkey FOREIGN KEY (merchant_id) REFERENCES public.merchants(id);


--
-- Name: product_variants product_variants_product_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.product_variants
    ADD CONSTRAINT product_variants_product_id_fkey FOREIGN KEY (product_id) REFERENCES public.products(id) ON DELETE CASCADE;


--
-- Name: products products_merchant_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.products
    ADD CONSTRAINT products_merchant_id_fkey FOREIGN KEY (merchant_id) REFERENCES public.merchants(id);


--
-- Name: staged_changes staged_changes_merchant_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.staged_changes
    ADD CONSTRAINT staged_changes_merchant_id_fkey FOREIGN KEY (merchant_id) REFERENCES public.merchants(id);


--
-- PostgreSQL database dump complete
--
