package com.proactivecommerce.common.security;

import static org.assertj.core.api.Assertions.assertThat;
import static org.junit.jupiter.api.Assertions.assertThrows;

import com.proactivecommerce.common.api.ApiErrorCode;
import com.proactivecommerce.common.api.ApiException;
import com.proactivecommerce.common.web.CommonHeaders;
import java.util.UUID;
import org.junit.jupiter.api.Test;
import org.springframework.mock.web.MockHttpServletRequest;

class DemoActorContextResolverTest {

    private static final UUID CUSTOMER_ID = UUID.fromString("00000000-0000-0000-0000-000000000001");
    private static final UUID MERCHANT_ID = UUID.fromString("00000000-0000-0000-0000-000000000002");

    private final DemoActorContextResolver resolver = new DemoActorContextResolver(
            new ActorSubjectVerifier() {
                @Override
                public boolean customerExists(UUID customerId) {
                    return CUSTOMER_ID.equals(customerId);
                }

                @Override
                public boolean merchantExists(UUID merchantId) {
                    return MERCHANT_ID.equals(merchantId);
                }
            });

    @Test
    void resolvesCustomerFromSingleHeader() {
        MockHttpServletRequest request = requestWith(CommonHeaders.DEMO_CUSTOMER_ID, CUSTOMER_ID.toString());

        ActorContext context = resolver.resolve(request);

        assertThat(context.actorType()).isEqualTo(ActorType.CUSTOMER);
        assertThat(context.actorId()).isEqualTo(CUSTOMER_ID);
        assertThat(context.requireCustomerId()).isEqualTo(CUSTOMER_ID);
    }

    @Test
    void resolvesMerchantFromSingleHeader() {
        MockHttpServletRequest request = requestWith(CommonHeaders.DEMO_MERCHANT_ID, MERCHANT_ID.toString());

        ActorContext context = resolver.resolve(request);

        assertThat(context.actorType()).isEqualTo(ActorType.MERCHANT);
        assertThat(context.actorId()).isEqualTo(MERCHANT_ID);
        assertThat(context.requireMerchantId()).isEqualTo(MERCHANT_ID);
    }

    @Test
    void rejectsBothPrincipalHeaders() {
        MockHttpServletRequest request = new MockHttpServletRequest();
        request.addHeader(CommonHeaders.DEMO_CUSTOMER_ID, CUSTOMER_ID.toString());
        request.addHeader(CommonHeaders.DEMO_MERCHANT_ID, MERCHANT_ID.toString());

        ApiException ex = assertThrows(ApiException.class, () -> resolver.resolve(request));

        assertThat(ex.getCode()).isEqualTo(ApiErrorCode.VALIDATION_FAILED);
        assertThat(ex.getCode().status().value()).isEqualTo(400);
        assertThat(ex.getDetail()).contains("只能携带");
    }

    @Test
    void rejectsMissingPrincipalHeaders() {
        ApiException ex = assertThrows(ApiException.class, () -> resolver.resolve(new MockHttpServletRequest()));

        assertThat(ex.getCode()).isEqualTo(ApiErrorCode.UNAUTHENTICATED);
        assertThat(ex.getCode().status().value()).isEqualTo(401);
    }

    @Test
    void rejectsMalformedUuid() {
        MockHttpServletRequest request = requestWith(CommonHeaders.DEMO_CUSTOMER_ID, "not-a-uuid");

        ApiException ex = assertThrows(ApiException.class, () -> resolver.resolve(request));

        assertThat(ex.getCode()).isEqualTo(ApiErrorCode.VALIDATION_FAILED);
        assertThat(ex.getDetail()).contains("合法的 UUID");
    }

    @Test
    void rejectsNonCanonicalUuid() {
        MockHttpServletRequest request = requestWith(CommonHeaders.DEMO_MERCHANT_ID, "1-1-1-1-1");

        ApiException ex = assertThrows(ApiException.class, () -> resolver.resolve(request));

        assertThat(ex.getCode()).isEqualTo(ApiErrorCode.VALIDATION_FAILED);
    }

    @Test
    void rejectsBlankHeaderValue() {
        MockHttpServletRequest request = requestWith(CommonHeaders.DEMO_CUSTOMER_ID, " ");

        ApiException ex = assertThrows(ApiException.class, () -> resolver.resolve(request));

        assertThat(ex.getCode()).isEqualTo(ApiErrorCode.VALIDATION_FAILED);
    }

    @Test
    void rejectsUnknownCustomerSubject() {
        MockHttpServletRequest request = requestWith(
                CommonHeaders.DEMO_CUSTOMER_ID, UUID.randomUUID().toString());

        ApiException ex = assertThrows(ApiException.class, () -> resolver.resolve(request));

        assertThat(ex.getCode()).isEqualTo(ApiErrorCode.UNAUTHENTICATED);
        assertThat(ex.getDetail()).contains("消费者主体不存在");
    }

    @Test
    void rejectsUnknownMerchantSubject() {
        MockHttpServletRequest request = requestWith(
                CommonHeaders.DEMO_MERCHANT_ID, UUID.randomUUID().toString());

        ApiException ex = assertThrows(ApiException.class, () -> resolver.resolve(request));

        assertThat(ex.getCode()).isEqualTo(ApiErrorCode.UNAUTHENTICATED);
        assertThat(ex.getDetail()).contains("商家主体不存在");
    }

    private static MockHttpServletRequest requestWith(String header, String value) {
        MockHttpServletRequest request = new MockHttpServletRequest();
        request.addHeader(header, value);
        return request;
    }
}
