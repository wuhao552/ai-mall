package com.proactivecommerce.behavior.api.dto;

import java.util.UUID;

public record BehaviorEventResponse(boolean accepted, UUID eventId) {
}
