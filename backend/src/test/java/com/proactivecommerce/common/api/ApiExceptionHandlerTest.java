package com.proactivecommerce.common.api;

import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.content;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.header;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

import com.proactivecommerce.common.web.CommonHeaders;
import com.proactivecommerce.common.web.RequestIdFilter;
import jakarta.validation.Valid;
import jakarta.validation.constraints.NotBlank;
import org.junit.jupiter.api.Test;
import org.springframework.http.MediaType;
import org.springframework.test.web.servlet.MockMvc;
import org.springframework.test.web.servlet.setup.MockMvcBuilders;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;

class ApiExceptionHandlerTest {

    private final MockMvc mockMvc = MockMvcBuilders
            .standaloneSetup(new TestController())
            .setControllerAdvice(new ApiExceptionHandler())
            .addFilters(new RequestIdFilter())
            .build();

    @Test
    void apiExceptionBecomesProblemDetailsWithRequestId() throws Exception {
        mockMvc.perform(get("/test/api-exception")
                        .header(CommonHeaders.REQUEST_ID, "client-request-123"))
                .andExpect(status().isConflict())
                .andExpect(content().contentTypeCompatibleWith(MediaType.APPLICATION_PROBLEM_JSON))
                .andExpect(header().string(CommonHeaders.REQUEST_ID, "client-request-123"))
                .andExpect(jsonPath("$.type").value("https://proactive-commerce.local/errors/stale-target-version"))
                .andExpect(jsonPath("$.title").value("目标版本已过期"))
                .andExpect(jsonPath("$.status").value(409))
                .andExpect(jsonPath("$.detail").value("库存版本已变化"))
                .andExpect(jsonPath("$.instance").value("/test/api-exception"))
                .andExpect(jsonPath("$.code").value("STALE_TARGET_VERSION"))
                .andExpect(jsonPath("$.requestId").value("client-request-123"))
                .andExpect(jsonPath("$.stackTrace").doesNotExist())
                .andExpect(jsonPath("$.trace").doesNotExist());
    }

    @Test
    void bodyValidationErrorsBecomeProblemDetails() throws Exception {
        mockMvc.perform(post("/test/validation")
                        .contentType(MediaType.APPLICATION_JSON)
                        .content("{}"))
                .andExpect(status().isBadRequest())
                .andExpect(content().contentTypeCompatibleWith(MediaType.APPLICATION_PROBLEM_JSON))
                .andExpect(jsonPath("$.code").value("VALIDATION_FAILED"))
                .andExpect(jsonPath("$.errors[0].field").value("name"))
                .andExpect(jsonPath("$.errors[0].message").value("name 不能为空"))
                .andExpect(jsonPath("$.requestId").isNotEmpty())
                .andExpect(jsonPath("$.stackTrace").doesNotExist());
    }

    @Test
    void typeMismatchBecomesValidationProblem() throws Exception {
        mockMvc.perform(get("/test/type").param("limit", "abc"))
                .andExpect(status().isBadRequest())
                .andExpect(content().contentTypeCompatibleWith(MediaType.APPLICATION_PROBLEM_JSON))
                .andExpect(jsonPath("$.code").value("VALIDATION_FAILED"))
                .andExpect(jsonPath("$.errors[0].field").value("limit"));
    }

    @Test
    void unexpectedExceptionDoesNotLeakDetails() throws Exception {
        mockMvc.perform(get("/test/unexpected"))
                .andExpect(status().isInternalServerError())
                .andExpect(content().contentTypeCompatibleWith(MediaType.APPLICATION_PROBLEM_JSON))
                .andExpect(jsonPath("$.code").value("INTERNAL_ERROR"))
                .andExpect(jsonPath("$.detail").value("服务器处理请求时发生错误"))
                .andExpect(jsonPath("$.detail").value(org.hamcrest.Matchers.not(
                        org.hamcrest.Matchers.containsString("sensitive"))))
                .andExpect(jsonPath("$.stackTrace").doesNotExist());
    }

    @RestController
    static class TestController {

        @GetMapping("/test/api-exception")
        String apiException() {
            throw new ApiException(ApiErrorCode.STALE_TARGET_VERSION, "库存版本已变化");
        }

        @PostMapping("/test/validation")
        String validation(@Valid @RequestBody ValidationRequest request) {
            return request.name();
        }

        @GetMapping("/test/type")
        String type(@RequestParam int limit) {
            return String.valueOf(limit);
        }

        @GetMapping("/test/unexpected")
        String unexpected() {
            throw new RuntimeException("sensitive internal detail");
        }
    }

    record ValidationRequest(@NotBlank(message = "name 不能为空") String name) {
    }
}
