package com.proactivecommerce.common.security;

import static org.assertj.core.api.Assertions.assertThat;
import static org.junit.jupiter.api.Assertions.assertThrows;

import com.proactivecommerce.common.api.ApiErrorCode;
import com.proactivecommerce.common.api.ApiException;
import com.proactivecommerce.common.web.CommonHeaders;
import org.junit.jupiter.api.Test;
import org.springframework.mock.web.MockHttpServletRequest;
import org.springframework.mock.web.MockHttpServletResponse;

class InternalTokenInterceptorTest {

    private final InternalTokenInterceptor interceptor = new InternalTokenInterceptor("local-test-token");

    @Test
    void acceptsMatchingToken() {
        MockHttpServletRequest request = new MockHttpServletRequest();
        request.addHeader(CommonHeaders.INTERNAL_TOKEN, "local-test-token");

        boolean allowed = interceptor.preHandle(request, new MockHttpServletResponse(), new Object());

        assertThat(allowed).isTrue();
    }

    @Test
    void rejectsMissingToken() {
        ApiException ex = assertThrows(ApiException.class,
                () -> interceptor.preHandle(new MockHttpServletRequest(), new MockHttpServletResponse(), new Object()));

        assertThat(ex.getCode()).isEqualTo(ApiErrorCode.UNAUTHENTICATED);
    }

    @Test
    void rejectsWrongToken() {
        MockHttpServletRequest request = new MockHttpServletRequest();
        request.addHeader(CommonHeaders.INTERNAL_TOKEN, "not-the-token");

        ApiException ex = assertThrows(ApiException.class,
                () -> interceptor.preHandle(request, new MockHttpServletResponse(), new Object()));

        assertThat(ex.getCode()).isEqualTo(ApiErrorCode.UNAUTHENTICATED);
    }

    @Test
    void failsClosedWhenTokenIsNotConfigured() {
        InternalTokenInterceptor unconfigured = new InternalTokenInterceptor("  ");
        MockHttpServletRequest request = new MockHttpServletRequest();
        request.addHeader(CommonHeaders.INTERNAL_TOKEN, "anything");

        ApiException ex = assertThrows(ApiException.class,
                () -> unconfigured.preHandle(request, new MockHttpServletResponse(), new Object()));

        assertThat(ex.getCode()).isEqualTo(ApiErrorCode.UNAUTHENTICATED);
    }
}
