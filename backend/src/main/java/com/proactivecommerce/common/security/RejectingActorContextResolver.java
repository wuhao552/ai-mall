package com.proactivecommerce.common.security;

import com.proactivecommerce.common.api.ApiErrorCode;
import com.proactivecommerce.common.api.ApiException;
import jakarta.servlet.http.HttpServletRequest;
import org.springframework.context.annotation.Profile;
import org.springframework.stereotype.Component;

/**
 * Outside the {@code local} profile the demo headers are ignored and every
 * request that needs an actor is rejected until real authentication exists.
 */
@Component
@Profile("!local")
public class RejectingActorContextResolver implements ActorContextResolver {

    @Override
    public ActorContext resolve(HttpServletRequest request) {
        throw new ApiException(ApiErrorCode.UNAUTHENTICATED,
                "当前环境不接受 demo 主体请求头，且尚未提供正式认证凭据");
    }
}
