package com.proactivecommerce.common.api;

import java.util.List;

/**
 * Common cursor pagination response shape: {@code items} plus an opaque
 * {@code nextCursor} (null when there is no next page).
 */
public record CursorPage<T>(List<T> items, String nextCursor) {

    public CursorPage {
        items = items == null ? List.of() : List.copyOf(items);
    }

    public static <T> CursorPage<T> of(List<T> items, String nextCursor) {
        return new CursorPage<>(items, nextCursor);
    }
}
