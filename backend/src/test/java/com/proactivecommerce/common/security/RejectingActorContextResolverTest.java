package com.proactivecommerce.common.security;

import static org.assertj.core.api.Assertions.assertThat;
import static org.junit.jupiter.api.Assertions.assertThrows;

import com.proactivecommerce.common.api.ApiErrorCode;
import com.proactivecommerce.common.api.ApiException;
import com.proactivecommerce.common.web.CommonHeaders;
import org.junit.jupiter.api.Test;
import org.springframework.mock.web.MockHttpServletRequest;

class RejectingActorContextResolverTest {

    private final RejectingActorContextResolver resolver = new RejectingActorContextResolver();

    @Test
    void rejectsValidDemoHeadersOutsideLocalProfile() {
        MockHttpServletRequest request = new MockHttpServletRequest();
        request.addHeader(CommonHeaders.DEMO_CUSTOMER_ID, "00000000-0000-0000-0000-000000000001");

        ApiException ex = assertThrows(ApiException.class, () -> resolver.resolve(request));

        assertThat(ex.getCode()).isEqualTo(ApiErrorCode.UNAUTHENTICATED);
        assertThat(ex.getCode().status().value()).isEqualTo(401);
    }

    @Test
    void rejectsRequestsWithoutHeadersInsideLocalProfile() {
        ApiException ex = assertThrows(ApiException.class,
                () -> resolver.resolve(new MockHttpServletRequest()));

        assertThat(ex.getCode()).isEqualTo(ApiErrorCode.UNAUTHENTICATED);
    }
}
