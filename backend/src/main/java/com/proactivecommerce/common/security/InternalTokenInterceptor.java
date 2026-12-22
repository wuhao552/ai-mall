package com.proactivecommerce.common.security;

import com.proactivecommerce.common.api.ApiErrorCode;
import com.proactivecommerce.common.api.ApiException;
import com.proactivecommerce.common.web.CommonHeaders;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpServletResponse;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import org.springframework.web.servlet.HandlerInterceptor;

/**
 * Guards {@code /internal/v1/**} with the backend's service token.
 *
 * <p>The token comes from {@code INTERNAL_BACKEND_TOKEN}. An empty token is
 * treated as "not configured" and fails closed. Comparison is done on
 * fixed-size SHA-256 digests with {@link MessageDigest#isEqual(byte[], byte[])}.
 */
public class InternalTokenInterceptor implements HandlerInterceptor {

    private final byte[] expectedDigest;

    public InternalTokenInterceptor(String expectedToken) {
        this.expectedDigest = expectedToken == null || expectedToken.isBlank()
                ? null
                : digest(expectedToken);
    }

    @Override
    public boolean preHandle(HttpServletRequest request, HttpServletResponse response, Object handler) {
        if (expectedDigest == null) {
            throw new ApiException(ApiErrorCode.UNAUTHENTICATED,
                    "内部服务令牌未配置，拒绝访问内部接口");
        }
        String provided = request.getHeader(CommonHeaders.INTERNAL_TOKEN);
        if (provided == null) {
            throw new ApiException(ApiErrorCode.UNAUTHENTICATED, "缺少内部服务令牌");
        }
        if (!MessageDigest.isEqual(expectedDigest, digest(provided))) {
            throw new ApiException(ApiErrorCode.UNAUTHENTICATED, "内部服务令牌无效");
        }
        return true;
    }

    private static byte[] digest(String value) {
        try {
            return MessageDigest.getInstance("SHA-256").digest(value.getBytes(StandardCharsets.UTF_8));
        } catch (NoSuchAlgorithmException ex) {
            throw new IllegalStateException("SHA-256 is not available", ex);
        }
    }
}
