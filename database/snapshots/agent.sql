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
-- Name: alembic_version; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.alembic_version (
    version_num character varying(32) NOT NULL
);


--
-- Name: conversations; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.conversations (
    id uuid NOT NULL,
    channel text NOT NULL,
    customer_id uuid,
    merchant_id uuid,
    title text,
    status text DEFAULT 'ACTIVE'::text NOT NULL,
    last_message_at timestamp with time zone,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT ck_conversations_channel CHECK ((channel = ANY (ARRAY['shopping'::text, 'merchant'::text]))),
    CONSTRAINT ck_conversations_status CHECK ((status = ANY (ARRAY['ACTIVE'::text, 'ARCHIVED'::text]))),
    CONSTRAINT ck_conversations_subject_binding CHECK ((((channel = 'shopping'::text) AND (customer_id IS NOT NULL) AND (merchant_id IS NULL)) OR ((channel = 'merchant'::text) AND (merchant_id IS NOT NULL) AND (customer_id IS NULL))))
);


--
-- Name: memory_facts; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.memory_facts (
    id uuid NOT NULL,
    subject_type text NOT NULL,
    subject_id uuid NOT NULL,
    fact_key text NOT NULL,
    value jsonb NOT NULL,
    confidence numeric(4,3) DEFAULT 1.000 NOT NULL,
    source_type text NOT NULL,
    source_id uuid NOT NULL,
    status text DEFAULT 'ACTIVE'::text NOT NULL,
    sensitivity text DEFAULT 'LOW'::text NOT NULL,
    expires_at timestamp with time zone,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT ck_memory_facts_confidence CHECK (((confidence >= (0)::numeric) AND (confidence <= (1)::numeric))),
    CONSTRAINT ck_memory_facts_fact_key_not_empty CHECK ((char_length(TRIM(BOTH FROM fact_key)) > 0)),
    CONSTRAINT ck_memory_facts_sensitivity CHECK ((sensitivity = ANY (ARRAY['LOW'::text, 'MEDIUM'::text, 'HIGH'::text]))),
    CONSTRAINT ck_memory_facts_status CHECK ((status = ANY (ARRAY['ACTIVE'::text, 'INVALIDATED'::text, 'DELETED'::text]))),
    CONSTRAINT ck_memory_facts_subject_type CHECK ((subject_type = ANY (ARRAY['CUSTOMER'::text, 'MERCHANT'::text])))
);


--
-- Name: messages; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.messages (
    id uuid NOT NULL,
    conversation_id uuid NOT NULL,
    role text NOT NULL,
    parts jsonb DEFAULT '[]'::jsonb NOT NULL,
    meta jsonb DEFAULT '{}'::jsonb NOT NULL,
    client_message_id uuid,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT ck_messages_meta_object CHECK ((jsonb_typeof(meta) = 'object'::text)),
    CONSTRAINT ck_messages_parts_array CHECK ((jsonb_typeof(parts) = 'array'::text)),
    CONSTRAINT ck_messages_role CHECK ((role = ANY (ARRAY['user'::text, 'assistant'::text])))
);


--
-- Name: proactive_actions; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.proactive_actions (
    id uuid NOT NULL,
    subject_type text NOT NULL,
    subject_id uuid NOT NULL,
    trigger_type text NOT NULL,
    dedupe_key text NOT NULL,
    status text NOT NULL,
    title text,
    body text,
    payload jsonb DEFAULT '{}'::jsonb NOT NULL,
    deep_link text,
    policy_version text DEFAULT 'v1'::text NOT NULL,
    reason text,
    scheduled_at timestamp with time zone,
    delivered_at timestamp with time zone,
    expires_at timestamp with time zone,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT ck_proactive_actions_dedupe_key_not_empty CHECK ((char_length(TRIM(BOTH FROM dedupe_key)) > 0)),
    CONSTRAINT ck_proactive_actions_payload_object CHECK ((jsonb_typeof(payload) = 'object'::text)),
    CONSTRAINT ck_proactive_actions_status CHECK ((status = ANY (ARRAY['SUPPRESSED'::text, 'SCHEDULED'::text, 'DELIVERED'::text, 'ACKED'::text, 'DISMISSED'::text, 'EXPIRED'::text, 'FAILED'::text]))),
    CONSTRAINT ck_proactive_actions_subject_type CHECK ((subject_type = ANY (ARRAY['CUSTOMER'::text, 'MERCHANT'::text]))),
    CONSTRAINT ck_proactive_actions_trigger_type_not_empty CHECK ((char_length(TRIM(BOTH FROM trigger_type)) > 0))
);


--
-- Name: processed_events; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.processed_events (
    event_id uuid NOT NULL,
    event_type text NOT NULL,
    processed_at timestamp with time zone DEFAULT now() NOT NULL,
    outcome text NOT NULL,
    CONSTRAINT ck_processed_events_event_type_not_empty CHECK ((char_length(TRIM(BOTH FROM event_type)) > 0)),
    CONSTRAINT ck_processed_events_outcome_not_empty CHECK ((char_length(TRIM(BOTH FROM outcome)) > 0))
);


--
-- Data for Name: alembic_version; Type: TABLE DATA; Schema: public; Owner: -
--

COPY public.alembic_version (version_num) FROM stdin;
0002_agent_core_tables
\.


--
-- Data for Name: conversations; Type: TABLE DATA; Schema: public; Owner: -
--

COPY public.conversations (id, channel, customer_id, merchant_id, title, status, last_message_at, created_at, updated_at) FROM stdin;
70000000-0000-4000-8000-000000000001	shopping	00000000-0000-0000-0000-000000000001	\N	咖啡机选购	ACTIVE	2026-12-22 13:03:32+08	2026-12-22 11:58:32+08	2026-12-22 13:03:32+08
70000000-0000-4000-8000-000000000002	merchant	\N	00000000-0000-0000-0000-000000000002	本周库存与补货	ACTIVE	2026-12-22 14:13:32+08	2026-12-22 12:58:32+08	2026-12-22 14:13:32+08
\.


--
-- Data for Name: memory_facts; Type: TABLE DATA; Schema: public; Owner: -
--

COPY public.memory_facts (id, subject_type, subject_id, fact_key, value, confidence, source_type, source_id, status, sensitivity, expires_at, created_at, updated_at) FROM stdin;
72000000-0000-4000-8000-000000000001	CUSTOMER	00000000-0000-0000-0000-000000000001	budget_max_minor	{"currency": "CNY", "amountMinor": 200000}	0.950	MESSAGE	71000000-0000-4000-8000-000000000001	ACTIVE	LOW	\N	2026-12-22 13:58:32+08	2026-12-22 13:58:32+08
72000000-0000-4000-8000-000000000002	CUSTOMER	00000000-0000-0000-0000-000000000001	preferred_category	{"category": "厨房电器"}	0.900	MESSAGE	71000000-0000-4000-8000-000000000001	ACTIVE	LOW	\N	2026-12-22 13:58:32+08	2026-12-22 13:58:32+08
\.


--
-- Data for Name: messages; Type: TABLE DATA; Schema: public; Owner: -
--

COPY public.messages (id, conversation_id, role, parts, meta, client_message_id, created_at) FROM stdin;
71000000-0000-4000-8000-000000000001	70000000-0000-4000-8000-000000000001	user	[{"text": "想给家里添一台意式咖啡机，预算 2000 元以内，最好能打奶泡。", "type": "text"}]	{}	90000000-0000-4000-8000-000000000001	2026-12-22 11:58:32+08
71000000-0000-4000-8000-000000000002	70000000-0000-4000-8000-000000000001	assistant	[{"text": "可以看看「拾光 Signature 意式半自动咖啡机」：15 巴泵压、带蒸汽棒，最近降价到 1,599 元，正好在你的预算内。", "type": "text"}, {"type": "ui", "payload": {"items": [{"title": "拾光 Signature 意式半自动咖啡机", "reason": "带蒸汽棒，当前价格在预算内", "currency": "CNY", "imageUrl": "/media/products/coffee-machine.webp", "available": true, "productId": "10000000-0000-4000-8000-000000000001", "variantId": "20000000-0000-4000-8000-000000000001", "priceMinor": 159900, "variantTitle": "哑光黑 · 15 巴"}]}, "blockType": "product_cards"}]	{"model": "deepseek-v4.1-flash-1214", "seeded": true, "provider": "anthropic", "finishReason": "stop"}	\N	2026-12-22 12:03:32+08
71000000-0000-4000-8000-000000000003	70000000-0000-4000-8000-000000000001	user	[{"text": "先帮我加入购物车吧。", "type": "text"}]	{}	90000000-0000-4000-8000-000000000002	2026-12-22 12:58:32+08
71000000-0000-4000-8000-000000000004	70000000-0000-4000-8000-000000000001	assistant	[{"text": "已经加入购物车了，随时可以继续比较或去结算。", "type": "text"}]	{"model": "deepseek-v4.1-flash-1214", "seeded": true, "provider": "anthropic", "finishReason": "stop"}	\N	2026-12-22 13:03:32+08
71000000-0000-4000-8000-000000000005	70000000-0000-4000-8000-000000000002	user	[{"text": "帮我看看最近有哪些商品需要补货？", "type": "text"}]	{}	90000000-0000-4000-8000-000000000003	2026-12-22 12:58:32+08
71000000-0000-4000-8000-000000000006	70000000-0000-4000-8000-000000000002	assistant	[{"text": "目前意式咖啡机库存 4 件、宠物狗床库存 3 件，都低于安全库存；建议优先补货咖啡机。", "type": "text"}]	{"model": "deepseek-v4.1-flash-1214", "seeded": true, "provider": "anthropic", "finishReason": "stop"}	\N	2026-12-22 13:58:32+08
71000000-0000-4000-8000-000000000007	70000000-0000-4000-8000-000000000002	user	[{"text": "那就给咖啡机补 20 件，提交审批吧。", "type": "text"}]	{}	90000000-0000-4000-8000-000000000004	2026-12-22 14:08:32+08
71000000-0000-4000-8000-000000000008	70000000-0000-4000-8000-000000000002	assistant	[{"text": "已生成补货建议：将咖啡机库存调整到 20 件，等待你在审批页确认。", "type": "text"}]	{"model": "deepseek-v4.1-flash-1214", "seeded": true, "provider": "anthropic", "finishReason": "stop"}	\N	2026-12-22 14:13:32+08
\.


--
-- Data for Name: proactive_actions; Type: TABLE DATA; Schema: public; Owner: -
--

COPY public.proactive_actions (id, subject_type, subject_id, trigger_type, dedupe_key, status, title, body, payload, deep_link, policy_version, reason, scheduled_at, delivered_at, expires_at, created_at, updated_at) FROM stdin;
73000000-0000-4000-8000-000000000001	CUSTOMER	00000000-0000-0000-0000-000000000001	PRICE_DROP	price_drop:00000000-0000-0000-0000-000000000001:20000000-0000-4000-8000-000000000001:159900:2026-12-22	DELIVERED	你关注的咖啡机降价了	购物车里的意式半自动咖啡机降价 100 元，现价 1,599 元。	{"currency": "CNY", "productId": "10000000-0000-4000-8000-000000000001", "variantId": "20000000-0000-4000-8000-000000000001", "newPriceMinor": 159900, "oldPriceMinor": 169900}	/products/10000000-0000-4000-8000-000000000001	v1	\N	2026-12-22 12:58:32+08	2026-12-22 13:58:32+08	2026-12-29 14:58:32+08	2026-12-22 12:58:32+08	2026-12-22 13:58:32+08
73000000-0000-4000-8000-000000000002	MERCHANT	00000000-0000-0000-0000-000000000002	LOW_STOCK	low_stock:00000000-0000-0000-0000-000000000002:20000000-0000-4000-8000-000000000001:4:2026-12-22	DELIVERED	库存预警：意式咖啡机	当前库存 4 件，低于安全库存 5 件，建议补货。	{"productId": "10000000-0000-4000-8000-000000000001", "variantId": "20000000-0000-4000-8000-000000000001", "safetyStock": 5, "availableQty": 4}	/merchant/inventory	v1	\N	2026-12-22 12:58:32+08	2026-12-22 12:58:32+08	2026-12-24 14:58:32+08	2026-12-22 12:58:32+08	2026-12-22 12:58:32+08
73000000-0000-4000-8000-000000000003	CUSTOMER	00000000-0000-0000-0000-000000000011	PRICE_DROP	price_drop:00000000-0000-0000-0000-000000000011:20000000-0000-4000-8000-000000000001:159900:2026-12-22	SUPPRESSED	咖啡机降价提醒	你关注的意式半自动咖啡机降价 100 元。	{"currency": "CNY", "productId": "10000000-0000-4000-8000-000000000001", "variantId": "20000000-0000-4000-8000-000000000001", "newPriceMinor": 159900, "oldPriceMinor": 169900}	/products/10000000-0000-4000-8000-000000000001	v1	CONSENT_MISSING	\N	\N	2026-12-29 14:58:32+08	2026-12-22 13:58:32+08	2026-12-22 13:58:32+08
\.


--
-- Data for Name: processed_events; Type: TABLE DATA; Schema: public; Owner: -
--

COPY public.processed_events (event_id, event_type, processed_at, outcome) FROM stdin;
60000000-0000-4000-8000-000000000001	behavior.event.recorded	2026-12-22 12:08:38+08	PROCESSED
60000000-0000-4000-8000-000000000002	price.changed	2026-12-21 14:58:38+08	PROCESSED
60000000-0000-4000-8000-000000000003	inventory.level.changed	2026-12-22 12:58:38+08	PROCESSED
60000000-0000-4000-8000-000000000004	order.placed	2026-12-19 14:58:38+08	PROCESSED
60000000-0000-4000-8000-000000000005	promotion.activated	2026-12-22 02:58:38+08	PROCESSED
60000000-0000-4000-8000-000000000006	customer.consent.updated	2026-12-11 14:58:38+08	PROCESSED
\.


--
-- Name: alembic_version alembic_version_pkc; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.alembic_version
    ADD CONSTRAINT alembic_version_pkc PRIMARY KEY (version_num);


--
-- Name: conversations conversations_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.conversations
    ADD CONSTRAINT conversations_pkey PRIMARY KEY (id);


--
-- Name: memory_facts memory_facts_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.memory_facts
    ADD CONSTRAINT memory_facts_pkey PRIMARY KEY (id);


--
-- Name: messages messages_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.messages
    ADD CONSTRAINT messages_pkey PRIMARY KEY (id);


--
-- Name: proactive_actions proactive_actions_dedupe_key_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.proactive_actions
    ADD CONSTRAINT proactive_actions_dedupe_key_key UNIQUE (dedupe_key);


--
-- Name: proactive_actions proactive_actions_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.proactive_actions
    ADD CONSTRAINT proactive_actions_pkey PRIMARY KEY (id);


--
-- Name: processed_events processed_events_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.processed_events
    ADD CONSTRAINT processed_events_pkey PRIMARY KEY (event_id);


--
-- Name: ix_conversations_customer_last_message; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_conversations_customer_last_message ON public.conversations USING btree (customer_id, last_message_at);


--
-- Name: ix_conversations_merchant_last_message; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_conversations_merchant_last_message ON public.conversations USING btree (merchant_id, last_message_at);


--
-- Name: ix_memory_facts_subject_status; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_memory_facts_subject_status ON public.memory_facts USING btree (subject_type, subject_id, status);


--
-- Name: ix_messages_conversation_created; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_messages_conversation_created ON public.messages USING btree (conversation_id, created_at);


--
-- Name: ix_proactive_actions_status_scheduled; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_proactive_actions_status_scheduled ON public.proactive_actions USING btree (status, scheduled_at);


--
-- Name: ix_proactive_actions_subject_status; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_proactive_actions_subject_status ON public.proactive_actions USING btree (subject_type, subject_id, status, created_at);


--
-- Name: ix_processed_events_processed_at; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_processed_events_processed_at ON public.processed_events USING btree (processed_at);


--
-- Name: uq_memory_facts_active_subject_fact; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX uq_memory_facts_active_subject_fact ON public.memory_facts USING btree (subject_type, subject_id, fact_key) WHERE (status = 'ACTIVE'::text);


--
-- Name: uq_messages_conversation_client_message; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX uq_messages_conversation_client_message ON public.messages USING btree (conversation_id, client_message_id) WHERE (client_message_id IS NOT NULL);


--
-- Name: messages messages_conversation_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.messages
    ADD CONSTRAINT messages_conversation_id_fkey FOREIGN KEY (conversation_id) REFERENCES public.conversations(id) ON DELETE CASCADE;


--
-- PostgreSQL database dump complete
--
