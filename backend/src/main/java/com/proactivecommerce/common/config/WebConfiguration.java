package com.proactivecommerce.common.config;

import com.proactivecommerce.common.security.ActorContextArgumentResolver;
import com.proactivecommerce.common.security.ActorContextResolver;
import com.proactivecommerce.common.security.InternalTokenInterceptor;
import java.util.List;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.context.annotation.Configuration;
import org.springframework.web.method.support.HandlerMethodArgumentResolver;
import org.springframework.web.servlet.config.annotation.InterceptorRegistry;
import org.springframework.web.servlet.config.annotation.WebMvcConfigurer;

/**
 * Registers the shared identity argument resolver and the internal service
 * token guard for the internal API namespace.
 */
@Configuration(proxyBeanMethods = false)
public class WebConfiguration implements WebMvcConfigurer {

    private final ActorContextResolver actorContextResolver;
    private final String internalBackendToken;

    public WebConfiguration(ActorContextResolver actorContextResolver,
            @Value("${INTERNAL_BACKEND_TOKEN:}") String internalBackendToken) {
        this.actorContextResolver = actorContextResolver;
        this.internalBackendToken = internalBackendToken;
    }

    @Override
    public void addArgumentResolvers(List<HandlerMethodArgumentResolver> resolvers) {
        resolvers.add(new ActorContextArgumentResolver(actorContextResolver));
    }

    @Override
    public void addInterceptors(InterceptorRegistry registry) {
        registry.addInterceptor(new InternalTokenInterceptor(internalBackendToken))
                .addPathPatterns("/internal/v1", "/internal/v1/**");
    }
}
