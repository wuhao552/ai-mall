package com.proactivecommerce.common.persistence;

import jakarta.persistence.EntityManager;
import jakarta.persistence.PersistenceContext;
import java.util.Objects;
import org.springframework.stereotype.Component;

/**
 * PostgreSQL transaction-scoped advisory locks. Callers must already be inside
 * a transaction; the lock is released on commit or rollback.
 */
@Component
public class TransactionLocks {

    @PersistenceContext
    private EntityManager entityManager;

    public void lock(String key) {
        Objects.requireNonNull(key, "key");
        entityManager.createNativeQuery(
                        "SELECT pg_advisory_xact_lock(hashtextextended(CAST(:key AS text), 0::bigint))")
                .setParameter("key", key)
                .getResultList();
    }
}
