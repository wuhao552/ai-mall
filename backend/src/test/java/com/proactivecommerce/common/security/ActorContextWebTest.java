package com.proactivecommerce.common.security;

import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.content;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

import com.proactivecommerce.common.api.ApiExceptionHandler;
import com.proactivecommerce.common.web.CommonHeaders;
import com.proactivecommerce.common.web.RequestIdFilter;
import java.util.Map;
import java.util.UUID;
import org.junit.jupiter.api.Test;
import org.springframework.http.MediaType;
import org.springframework.test.web.servlet.MockMvc;
import org.springframework.test.web.servlet.setup.MockMvcBuilders;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RestController;

class ActorContextWebTest {

    private static final UUID CUSTOMER_ID = UUID.fromString("00000000-0000-0000-0000-000000000001");

    private final MockMvc mockMvc = MockMvcBuilders
            .standaloneSetup(new ActorController())
            .setControllerAdvice(new ApiExceptionHandler())
            .setCustomArgumentResolvers(
                    new ActorContextArgumentResolver(new DemoActorContextResolver(
                            new ActorSubjectVerifier() {
                                @Override
                                public boolean customerExists(UUID customerId) {
                                    return true;
                                }

                                @Override
                                public boolean merchantExists(UUID merchantId) {
                                    return true;
                                }
                            })))
            .addFilters(new RequestIdFilter())
            .build();

    @Test
    void injectsCustomerActorIntoController() throws Exception {
        mockMvc.perform(get("/test/actor").header(CommonHeaders.DEMO_CUSTOMER_ID, CUSTOMER_ID.toString()))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.type").value("CUSTOMER"))
                .andExpect(jsonPath("$.id").value(CUSTOMER_ID.toString()));
    }

    @Test
    void ambiguousHeadersProduceProblemDetails() throws Exception {
        mockMvc.perform(get("/test/actor")
                        .header(CommonHeaders.DEMO_CUSTOMER_ID, CUSTOMER_ID.toString())
                        .header(CommonHeaders.DEMO_MERCHANT_ID, "00000000-0000-0000-0000-000000000002"))
                .andExpect(status().isBadRequest())
                .andExpect(content().contentTypeCompatibleWith(MediaType.APPLICATION_PROBLEM_JSON))
                .andExpect(jsonPath("$.code").value("VALIDATION_FAILED"))
                .andExpect(jsonPath("$.requestId").isNotEmpty());
    }

    @Test
    void missingHeadersProduceUnauthenticatedProblemDetails() throws Exception {
        mockMvc.perform(get("/test/actor"))
                .andExpect(status().isUnauthorized())
                .andExpect(content().contentTypeCompatibleWith(MediaType.APPLICATION_PROBLEM_JSON))
                .andExpect(jsonPath("$.code").value("UNAUTHENTICATED"));
    }

    @RestController
    static class ActorController {

        @GetMapping("/test/actor")
        Map<String, Object> actor(ActorContext actorContext) {
            return Map.of(
                    "type", actorContext.actorType().name(),
                    "id", actorContext.actorId().toString());
        }
    }
}
