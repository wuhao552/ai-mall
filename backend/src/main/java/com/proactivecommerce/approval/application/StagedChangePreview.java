package com.proactivecommerce.approval.application;

import com.proactivecommerce.approval.api.dto.ChangeDiffItem;
import java.util.List;
import java.util.Map;

public record StagedChangePreview(Map<String, Object> currentTarget, List<ChangeDiffItem> diff) {

    public StagedChangePreview {
        diff = diff == null ? List.of() : List.copyOf(diff);
    }
}
