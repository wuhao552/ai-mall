package com.proactivecommerce.common.api;

import java.net.URI;
import java.util.Locale;
import org.springframework.http.HttpStatus;

/**
 * Stable error codes returned in RFC 9457 Problem Details responses.
 */
public enum ApiErrorCode {

    VALIDATION_FAILED(HttpStatus.BAD_REQUEST, "请求校验失败", "请求参数校验失败"),
    NOT_FOUND(HttpStatus.NOT_FOUND, "资源不存在", "请求的资源不存在"),
    CONFLICT(HttpStatus.CONFLICT, "资源冲突", "请求与当前资源状态冲突"),
    STALE_TARGET_VERSION(HttpStatus.CONFLICT, "目标版本已过期", "目标资源已被修改，请重新读取后再试"),
    IDEMPOTENCY_CONFLICT(HttpStatus.CONFLICT, "幂等键冲突", "相同的 Idempotency-Key 已用于不同的请求"),
    DUPLICATE_CLIENT_MESSAGE(HttpStatus.CONFLICT, "重复的客户端消息", "该消息已被处理"),
    RATE_LIMITED(HttpStatus.TOO_MANY_REQUESTS, "请求过于频繁", "请求过于频繁，请稍后再试"),
    UNAUTHENTICATED(HttpStatus.UNAUTHORIZED, "未认证", "缺少有效的身份信息"),
    FORBIDDEN(HttpStatus.FORBIDDEN, "无权限", "当前主体无权执行该操作"),
    METHOD_NOT_ALLOWED(HttpStatus.METHOD_NOT_ALLOWED, "请求方法不支持", "该请求方法不受支持"),
    NOT_ACCEPTABLE(HttpStatus.NOT_ACCEPTABLE, "不可接受的响应类型", "无法生成客户端可接受的响应"),
    UNSUPPORTED_MEDIA_TYPE(HttpStatus.UNSUPPORTED_MEDIA_TYPE, "不支持的内容类型", "请求的 Content-Type 不受支持"),
    SERVICE_UNAVAILABLE(HttpStatus.SERVICE_UNAVAILABLE, "服务暂不可用", "服务暂时不可用，请稍后再试"),
    INTERNAL_ERROR(HttpStatus.INTERNAL_SERVER_ERROR, "服务器内部错误", "服务器处理请求时发生错误");

    private static final String TYPE_PREFIX = "https://proactive-commerce.local/errors/";

    private final HttpStatus status;
    private final String title;
    private final String defaultDetail;

    ApiErrorCode(HttpStatus status, String title, String defaultDetail) {
        this.status = status;
        this.title = title;
        this.defaultDetail = defaultDetail;
    }

    public HttpStatus status() {
        return status;
    }

    public String title() {
        return title;
    }

    public String defaultDetail() {
        return defaultDetail;
    }

    public URI type() {
        return URI.create(TYPE_PREFIX + name().toLowerCase(Locale.ROOT).replace('_', '-'));
    }

    public static ApiErrorCode fromStatus(int status) {
        return switch (status) {
            case 400 -> VALIDATION_FAILED;
            case 401 -> UNAUTHENTICATED;
            case 403 -> FORBIDDEN;
            case 404 -> NOT_FOUND;
            case 405 -> METHOD_NOT_ALLOWED;
            case 406 -> NOT_ACCEPTABLE;
            case 409 -> CONFLICT;
            case 415 -> UNSUPPORTED_MEDIA_TYPE;
            case 429 -> RATE_LIMITED;
            case 500 -> INTERNAL_ERROR;
            case 503 -> SERVICE_UNAVAILABLE;
            default -> status >= 500 ? INTERNAL_ERROR : VALIDATION_FAILED;
        };
    }
}
