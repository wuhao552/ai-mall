package com.proactivecommerce.common.config;

import java.time.Duration;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import org.springframework.http.client.SimpleClientHttpRequestFactory;
import org.springframework.web.client.RestClient;

@Configuration(proxyBeanMethods = false)
public class OutboxConfiguration {

    @Bean
    public RestClient outboxRestClient(
            @Value("${app.outbox.ai-base-url:${AI_SERVICE_BASE_URL:http://localhost:8000}}") String baseUrl,
            @Value("${app.outbox.timeout-ms:3000}") long timeoutMs) {
        String normalizedBaseUrl = baseUrl.endsWith("/")
                ? baseUrl.substring(0, baseUrl.length() - 1)
                : baseUrl;
        SimpleClientHttpRequestFactory requestFactory = new SimpleClientHttpRequestFactory();
        Duration timeout = Duration.ofMillis(Math.max(1, timeoutMs));
        requestFactory.setConnectTimeout(timeout);
        requestFactory.setReadTimeout(timeout);
        return RestClient.builder().baseUrl(normalizedBaseUrl).requestFactory(requestFactory).build();
    }
}
