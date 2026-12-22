package com.proactivecommerce.common.api;

import java.time.Instant;
import java.time.format.DateTimeParseException;
import java.util.List;

/**
 * Inclusive-exclusive UTC time range for analytics queries.
 */
public record TimeRange(Instant from, Instant to) {

    public static TimeRange parse(String fromRaw, String toRaw) {
        Instant from = parseInstant(fromRaw, "from");
        Instant to = parseInstant(toRaw, "to");
        if (!from.isBefore(to)) {
            throw ApiException.validation("from 必须早于 to",
                    List.of(new FieldViolation("from", "from 必须早于 to")));
        }
        return new TimeRange(from, to);
    }

    private static Instant parseInstant(String raw, String field) {
        if (raw == null || raw.isBlank()) {
            throw ApiException.validation(field + " 不能为空",
                    List.of(new FieldViolation(field, "不能为空")));
        }
        try {
            return Instant.parse(raw.trim());
        } catch (DateTimeParseException ex) {
            throw ApiException.validation(field + " 必须是 ISO 8601 UTC 时间",
                    List.of(new FieldViolation(field, "例如 2026-12-22T08:00:00Z")));
        }
    }
}
