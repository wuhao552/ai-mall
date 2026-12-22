package com.proactivecommerce.common.api;

import java.util.List;

/**
 * Validation for the Idempotency-Key header shared by order creation and
 * staged-change workflows.
 */
public final class IdempotencyKeys {

    public static final int MAX_LENGTH = 200;

    private IdempotencyKeys() {
    }

    public static String require(String rawKey) {
        if (rawKey == null || rawKey.isBlank()) {
            throw ApiException.validation("缺少或空的 Idempotency-Key 请求头",
                    List.of(new FieldViolation("Idempotency-Key", "不能为空")));
        }
        String key = rawKey.trim();
        if (key.length() > MAX_LENGTH) {
            throw ApiException.validation("Idempotency-Key 请求头过长",
                    List.of(new FieldViolation("Idempotency-Key", "长度不能超过 " + MAX_LENGTH)));
        }
        return key;
    }
}
