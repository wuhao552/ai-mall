package com.proactivecommerce.common.health;

import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.content;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

import org.junit.jupiter.api.Test;
import org.springframework.http.MediaType;
import org.springframework.test.web.servlet.MockMvc;
import org.springframework.test.web.servlet.setup.MockMvcBuilders;

class HealthControllerTest {

    @Test
    void healthzIsAlwaysUp() throws Exception {
        MockMvc mockMvc = mockMvc(() -> false);

        mockMvc.perform(get("/healthz"))
                .andExpect(status().isOk())
                .andExpect(content().contentTypeCompatibleWith(MediaType.APPLICATION_JSON))
                .andExpect(jsonPath("$.status").value("UP"));
    }

    @Test
    void readyzIsUpWhenDatabaseProbeSucceeds() throws Exception {
        MockMvc mockMvc = mockMvc(() -> true);

        mockMvc.perform(get("/readyz"))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.status").value("UP"));
    }

    @Test
    void readyzIsServiceUnavailableWhenDatabaseProbeFails() throws Exception {
        MockMvc mockMvc = mockMvc(() -> false);

        mockMvc.perform(get("/readyz"))
                .andExpect(status().isServiceUnavailable())
                .andExpect(jsonPath("$.status").value("DOWN"));
    }

    private static MockMvc mockMvc(DatabaseReadinessProbe probe) {
        return MockMvcBuilders.standaloneSetup(new HealthController(probe)).build();
    }
}
