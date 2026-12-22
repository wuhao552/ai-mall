package com.proactivecommerce.common.api;

/**
 * A single validation error attached to the {@code errors} property of a
 * Problem Details response.
 */
public record FieldViolation(String field, String message) {
}
