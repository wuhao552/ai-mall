package com.proactivecommerce.common.health;

import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Component;

/**
 * Runs a minimal query against the primary data source for {@code /readyz}.
 */
@Component
public class JdbcDatabaseReadinessProbe implements DatabaseReadinessProbe {

    private static final Logger log = LoggerFactory.getLogger(JdbcDatabaseReadinessProbe.class);

    private final JdbcTemplate jdbcTemplate;

    public JdbcDatabaseReadinessProbe(JdbcTemplate jdbcTemplate) {
        this.jdbcTemplate = jdbcTemplate;
    }

    @Override
    public boolean isReady() {
        try {
            Integer result = jdbcTemplate.queryForObject("SELECT 1", Integer.class);
            return result != null && result == 1;
        } catch (RuntimeException ex) {
            log.warn("Database readiness check failed: {}", ex.getClass().getSimpleName());
            return false;
        }
    }
}
