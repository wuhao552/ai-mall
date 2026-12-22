package com.proactivecommerce.common.api;

import static org.assertj.core.api.Assertions.assertThat;
import static org.junit.jupiter.api.Assertions.assertThrows;

import org.junit.jupiter.api.Test;

class IdempotencyKeysTest {

    @Test
    void trimsAndAcceptsAValidKey() {
        assertThat(IdempotencyKeys.require("  order-key-1  ")).isEqualTo("order-key-1");
    }

    @Test
    void rejectsMissingBlankAndOversizedKeys() {
        assertValidationFailure(null);
        assertValidationFailure("   ");
        assertValidationFailure("x".repeat(IdempotencyKeys.MAX_LENGTH + 1));
        assertThat(IdempotencyKeys.require("x".repeat(IdempotencyKeys.MAX_LENGTH)))
                .hasSize(IdempotencyKeys.MAX_LENGTH);
    }

    private static void assertValidationFailure(String raw) {
        ApiException ex = assertThrows(ApiException.class, () -> IdempotencyKeys.require(raw));
        assertThat(ex.getCode()).isEqualTo(ApiErrorCode.VALIDATION_FAILED);
    }
}
