package com.proactivecommerce.common.web;

import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.content;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.header;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

import com.proactivecommerce.common.health.DatabaseReadinessProbe;
import com.proactivecommerce.common.health.HealthController;
import com.proactivecommerce.common.security.ActorContextResolver;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.webmvc.test.autoconfigure.WebMvcTest;
import org.springframework.http.MediaType;
import org.springframework.test.context.ActiveProfiles;
import org.springframework.test.context.bean.override.mockito.MockitoBean;
import org.springframework.test.web.servlet.MockMvc;

@WebMvcTest(controllers = HealthController.class)
@ActiveProfiles("test")
class UnknownPathWebTest {

    @Autowired
    private MockMvc mockMvc;

    @MockitoBean
    private DatabaseReadinessProbe readinessProbe;

    @MockitoBean
    private ActorContextResolver actorContextResolver;

    @Test
    void unknownPathReturnsProblemDetailsWithoutStartingTheDatabaseLayer() throws Exception {
        mockMvc.perform(get("/api/v1/does-not-exist")
                        .header(CommonHeaders.REQUEST_ID, "unknown-path-request"))
                .andExpect(status().isNotFound())
                .andExpect(content().contentTypeCompatibleWith(MediaType.APPLICATION_PROBLEM_JSON))
                .andExpect(header().string(CommonHeaders.REQUEST_ID, "unknown-path-request"))
                .andExpect(jsonPath("$.code").value("NOT_FOUND"))
                .andExpect(jsonPath("$.status").value(404))
                .andExpect(jsonPath("$.instance").value("/api/v1/does-not-exist"))
                .andExpect(jsonPath("$.requestId").value("unknown-path-request"))
                .andExpect(jsonPath("$.stackTrace").doesNotExist())
                .andExpect(jsonPath("$.trace").doesNotExist());
    }
}
