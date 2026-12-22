package com.proactivecommerce.common.health;

import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RestController;

/**
 * Liveness and database-aware readiness endpoints, kept outside the versioned
 * API paths and free of authentication.
 */
@RestController
public class HealthController {

    private final DatabaseReadinessProbe readinessProbe;

    public HealthController(DatabaseReadinessProbe readinessProbe) {
        this.readinessProbe = readinessProbe;
    }

    @GetMapping("/healthz")
    public HealthResponse healthz() {
        return new HealthResponse("UP");
    }

    @GetMapping("/readyz")
    public ResponseEntity<HealthResponse> readyz() {
        if (readinessProbe.isReady()) {
            return ResponseEntity.ok(new HealthResponse("UP"));
        }
        return ResponseEntity.status(HttpStatus.SERVICE_UNAVAILABLE).body(new HealthResponse("DOWN"));
    }

    public record HealthResponse(String status) {
    }
}
