package com.proactivecommerce.common.web;

/**
 * HTTP header names shared by the backend's public and internal APIs.
 */
public final class CommonHeaders {

    public static final String REQUEST_ID = "X-Request-Id";
    public static final String DEMO_CUSTOMER_ID = "X-Demo-Customer-Id";
    public static final String DEMO_MERCHANT_ID = "X-Demo-Merchant-Id";
    public static final String INTERNAL_TOKEN = "X-Internal-Token";
    public static final String IDEMPOTENCY_KEY = "Idempotency-Key";

    private CommonHeaders() {
    }
}
