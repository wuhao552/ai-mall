package com.proactivecommerce.common.security;

import java.util.UUID;

/**
 * Checks that a locally supplied demo subject exists with the matching role.
 * Implemented by the customer module so common code does not depend on its
 * repositories.
 */
public interface ActorSubjectVerifier {

    boolean customerExists(UUID customerId);

    boolean merchantExists(UUID merchantId);
}
