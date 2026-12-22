package com.proactivecommerce.common.config;

import io.swagger.v3.oas.models.OpenAPI;
import io.swagger.v3.oas.models.info.Info;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;

/**
 * Shared OpenAPI document metadata for the backend API.
 */
@Configuration(proxyBeanMethods = false)
public class OpenApiConfiguration {

    @Bean
    public OpenAPI proactiveCommerceOpenApi() {
        return new OpenAPI().info(new Info()
                .title("Proactive Commerce Backend API")
                .version("v1")
                .description("主动式智能导购与商家运营系统的 Spring Boot 后端接口"));
    }
}
