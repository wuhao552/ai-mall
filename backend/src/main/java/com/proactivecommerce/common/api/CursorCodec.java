package com.proactivecommerce.common.api;

import java.nio.charset.StandardCharsets;
import java.util.Base64;

/**
 * Encodes and decodes opaque cursor values with URL-safe Base64.
 *
 * <p>Each feature composes its own cursor content (for example a sort key and
 * an id) and uses this codec to make it opaque to clients. Malformed cursors
 * are rejected as validation errors.
 */
public final class CursorCodec {

    private CursorCodec() {
    }

    public static String encode(String raw) {
        if (raw == null) {
            return null;
        }
        return Base64.getUrlEncoder().withoutPadding()
                .encodeToString(raw.getBytes(StandardCharsets.UTF_8));
    }

    public static String decode(String cursor) {
        if (cursor == null || cursor.isBlank()) {
            return null;
        }
        try {
            return new String(Base64.getUrlDecoder().decode(cursor), StandardCharsets.UTF_8);
        } catch (IllegalArgumentException ex) {
            throw new ApiException(ApiErrorCode.VALIDATION_FAILED, "cursor 无效");
        }
    }
}
