package com.proactivecommerce.approval.application;

import com.proactivecommerce.approval.api.dto.StagedChangeDetailResponse;

public record StagedChangeCreateResult(StagedChangeDetailResponse change, boolean created) {
}
