package com.proactivecommerce.catalog.api.dto;

import java.util.UUID;

public record StoreResponse(UUID id, String name, String timezone, String currency) {
}
