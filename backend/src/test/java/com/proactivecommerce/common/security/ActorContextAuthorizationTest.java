package com.proactivecommerce.common.security;

import static org.assertj.core.api.Assertions.assertThat;
import static org.junit.jupiter.api.Assertions.assertThrows;

import com.proactivecommerce.common.api.ApiErrorCode;
import com.proactivecommerce.common.api.ApiException;
import java.util.UUID;
import org.junit.jupiter.api.Test;

class ActorContextAuthorizationTest {

    private static final UUID FIRST = UUID.fromString("00000000-0000-0000-0000-000000000001");
    private static final UUID SECOND = UUID.fromString("00000000-0000-0000-0000-000000000002");

    @Test
    void rejectsWrongActorTypeForCustomerEndpoints() {
        ApiException ex = assertThrows(ApiException.class,
                () -> ActorContext.merchant(FIRST).requireCustomerId());

        assertThat(ex.getCode()).isEqualTo(ApiErrorCode.FORBIDDEN);
    }

    @Test
    void rejectsWrongActorTypeForMerchantEndpoints() {
        ApiException ex = assertThrows(ApiException.class,
                () -> ActorContext.customer(FIRST).requireMerchantId());

        assertThat(ex.getCode()).isEqualTo(ApiErrorCode.FORBIDDEN);
    }

    @Test
    void rejectsAccessToAnotherSubject() {
        ApiException customer = assertThrows(ApiException.class,
                () -> ActorContext.customer(FIRST).requireCustomer(SECOND));
        ApiException merchant = assertThrows(ApiException.class,
                () -> ActorContext.merchant(FIRST).requireMerchant(SECOND));

        assertThat(customer.getCode()).isEqualTo(ApiErrorCode.FORBIDDEN);
        assertThat(merchant.getCode()).isEqualTo(ApiErrorCode.FORBIDDEN);
    }
}
