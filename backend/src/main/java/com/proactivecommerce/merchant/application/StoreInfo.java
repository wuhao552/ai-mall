package com.proactivecommerce.merchant.application;

import java.util.UUID;

public record StoreInfo(UUID id, String name, String timezone, String currency) {
}
