package com.proactivecommerce.common.health;

/**
 * Answers whether the database required for serving requests is reachable.
 */
@FunctionalInterface
public interface DatabaseReadinessProbe {

    boolean isReady();
}
