package com.proactivecommerce.common.api;

/**
 * Common cursor pagination request parameters.
 *
 * @param limit page size in the range 1..100, defaulting to 20
 * @param cursor opaque cursor from a previous page, or {@code null}
 */
public record PageQuery(int limit, String cursor) {

    public static final int DEFAULT_LIMIT = 20;
    public static final int MAX_LIMIT = 100;

    public PageQuery {
        if (limit < 1 || limit > MAX_LIMIT) {
            throw new IllegalArgumentException("limit must be between 1 and " + MAX_LIMIT);
        }
        if (cursor != null && cursor.isBlank()) {
            cursor = null;
        }
    }

    /**
     * Parses optional request parameters and rejects limits outside 1..100.
     */
    public static PageQuery of(Integer limit, String cursor) {
        int effectiveLimit = limit == null ? DEFAULT_LIMIT : limit;
        if (effectiveLimit < 1 || effectiveLimit > MAX_LIMIT) {
            throw new ApiException(ApiErrorCode.VALIDATION_FAILED,
                    "limit 必须在 1 到 " + MAX_LIMIT + " 之间");
        }
        return new PageQuery(effectiveLimit, cursor);
    }
}
