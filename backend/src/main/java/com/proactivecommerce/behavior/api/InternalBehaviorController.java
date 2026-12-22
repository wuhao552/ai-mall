package com.proactivecommerce.behavior.api;

import com.proactivecommerce.behavior.api.dto.BehaviorInterestItem;
import com.proactivecommerce.behavior.application.BehaviorInterestQueryService;
import com.proactivecommerce.common.api.ApiErrorCode;
import com.proactivecommerce.common.api.ApiException;
import com.proactivecommerce.common.api.CursorPage;
import com.proactivecommerce.common.api.FieldViolation;
import io.swagger.v3.oas.annotations.tags.Tag;
import java.time.Instant;
import java.time.format.DateTimeParseException;
import java.util.List;
import java.util.UUID;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;

/**
 * Service-only internal behavior endpoint. The {@code /internal/v1/**} token
 * interceptor protects it; it intentionally takes no actor context.
 */
@RestController
@RequestMapping("/internal/v1/behavior")
@Tag(name = "内部行为兴趣查询")
public class InternalBehaviorController {

    private final BehaviorInterestQueryService interestQueryService;

    public InternalBehaviorController(BehaviorInterestQueryService interestQueryService) {
        this.interestQueryService = interestQueryService;
    }

    @GetMapping("/interests")
    public CursorPage<BehaviorInterestItem> interests(
            @RequestParam UUID variantId,
            @RequestParam String since,
            @RequestParam(required = false) Integer limit,
            @RequestParam(required = false) String cursor) {
        Instant sinceInstant;
        try {
            sinceInstant = Instant.parse(since);
        } catch (DateTimeParseException ex) {
            throw ApiException.validation("since 必须是 ISO 8601 UTC 时间",
                    List.of(new FieldViolation("since", "例如 2026-12-22T08:00:00Z")));
        }
        return interestQueryService.query(variantId, sinceInstant, limit, cursor);
    }
}
