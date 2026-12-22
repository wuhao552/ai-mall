package com.proactivecommerce.approval.api.dto;

public record ChangeDiffItem(String field, Object currentValue, Object proposedValue) {
}
