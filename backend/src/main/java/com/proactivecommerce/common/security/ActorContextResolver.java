package com.proactivecommerce.common.security;

import jakarta.servlet.http.HttpServletRequest;

/**
 * Resolves the current actor for a request. Implementations are selected by
 * Spring profile: the demo-header implementation exists only under
 * {@code local}; every other profile rejects unauthenticated requests.
 */
public interface ActorContextResolver {

    ActorContext resolve(HttpServletRequest request);
}
