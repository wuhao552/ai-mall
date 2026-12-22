package com.proactivecommerce.common.api;

import java.util.List;
import java.util.Objects;

/**
 * Application exception that maps directly to a stable {@link ApiErrorCode}
 * and a Problem Details response.
 */
public class ApiException extends RuntimeException {

    private final ApiErrorCode code;
    private final String detail;
    private final List<FieldViolation> errors;

    public ApiException(ApiErrorCode code, String detail) {
        this(code, detail, List.of());
    }

    public ApiException(ApiErrorCode code, String detail, List<FieldViolation> errors) {
        super(detail);
        this.code = Objects.requireNonNull(code, "code");
        this.detail = detail;
        this.errors = errors == null ? List.of() : List.copyOf(errors);
    }

    public static ApiException of(ApiErrorCode code, String detail) {
        return new ApiException(code, detail);
    }

    public static ApiException validation(String detail, List<FieldViolation> errors) {
        return new ApiException(ApiErrorCode.VALIDATION_FAILED, detail, errors);
    }

    public ApiErrorCode getCode() {
        return code;
    }

    public String getDetail() {
        return detail;
    }

    public List<FieldViolation> getErrors() {
        return errors;
    }
}
