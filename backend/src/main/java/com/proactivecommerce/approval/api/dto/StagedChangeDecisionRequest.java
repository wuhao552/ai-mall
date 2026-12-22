package com.proactivecommerce.approval.api.dto;

import jakarta.validation.constraints.Size;

public record StagedChangeDecisionRequest(
        @Size(max = 1000, message = "note 不能超过 1000 个字符") String note) {
}
