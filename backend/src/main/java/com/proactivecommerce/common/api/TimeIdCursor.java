package com.proactivecommerce.common.api;

import java.time.Instant;
import java.time.format.DateTimeParseException;
import java.util.List;
import java.util.UUID;
import java.util.regex.Pattern;

/**
 * Opaque cursor for lists ordered by createdAt DESC, id DESC.
 */
public record TimeIdCursor(Instant createdAt, UUID id) {

    private static final Pattern CANONICAL_UUID = Pattern.compile(
            "^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$");

    public static String encode(Instant createdAt, UUID id) {
        return CursorCodec.encode(createdAt + "|" + id);
    }

    public static TimeIdCursor decode(String cursor) {
        String decoded = CursorCodec.decode(cursor);
        if (decoded == null) {
            return null;
        }
        int separator = decoded.lastIndexOf('|');
        if (separator <= 0 || separator == decoded.length() - 1) {
            throw invalidCursor();
        }
        String idText = decoded.substring(separator + 1);
        if (!CANONICAL_UUID.matcher(idText).matches()) {
            throw invalidCursor();
        }
        try {
            return new TimeIdCursor(Instant.parse(decoded.substring(0, separator)), UUID.fromString(idText));
        } catch (DateTimeParseException ex) {
            throw invalidCursor();
        }
    }

    private static ApiException invalidCursor() {
        return ApiException.validation("cursor 无效",
                List.of(new FieldViolation("cursor", "无效的游标")));
    }
}
