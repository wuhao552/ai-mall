package com.proactivecommerce.approval.api;

import com.proactivecommerce.approval.api.dto.CreateStagedChangeRequest;
import com.proactivecommerce.approval.api.dto.StagedChangeDetailResponse;
import com.proactivecommerce.approval.api.dto.StagedChangeSummaryResponse;
import com.proactivecommerce.approval.application.StagedChangeCreateResult;
import com.proactivecommerce.approval.application.StagedChangeService;
import com.proactivecommerce.approval.domain.RequestedByType;
import com.proactivecommerce.common.api.CursorPage;
import com.proactivecommerce.common.security.ActorContext;
import com.proactivecommerce.common.web.CommonHeaders;
import io.swagger.v3.oas.annotations.tags.Tag;
import jakarta.validation.Valid;
import java.util.UUID;
import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestHeader;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;

/**
 * Agent-facing change API with create/read operations only. Approval, rejection and direct
 * business mutations are deliberately absent so service credentials cannot bypass human review.
 */
@RestController
@RequestMapping("/internal/v1/merchants/{merchantId}/changes")
@Tag(name = "内部商家变更工具")
public class InternalStagedChangeController {

    private final StagedChangeService stagedChangeService;

    public InternalStagedChangeController(StagedChangeService stagedChangeService) {
        this.stagedChangeService = stagedChangeService;
    }

    @PostMapping
    public ResponseEntity<StagedChangeDetailResponse> create(@PathVariable UUID merchantId,
            @Valid @RequestBody CreateStagedChangeRequest request,
            @RequestHeader(value = CommonHeaders.IDEMPOTENCY_KEY, required = false) String idempotencyKey,
            ActorContext actor) {
        actor.requireMerchant(merchantId);
        StagedChangeCreateResult result = stagedChangeService.create(
                merchantId, RequestedByType.AGENT, merchantId, idempotencyKey, request);
        return ResponseEntity.status(result.created() ? HttpStatus.CREATED : HttpStatus.OK)
                .body(result.change());
    }

    @GetMapping
    public CursorPage<StagedChangeSummaryResponse> list(@PathVariable UUID merchantId,
            @RequestParam(required = false) String status,
            @RequestParam(required = false) Integer limit,
            @RequestParam(required = false) String cursor,
            ActorContext actor) {
        actor.requireMerchant(merchantId);
        return stagedChangeService.list(merchantId, status, limit, cursor);
    }

    @GetMapping("/{changeId}")
    public StagedChangeDetailResponse get(@PathVariable UUID merchantId,
            @PathVariable UUID changeId, ActorContext actor) {
        actor.requireMerchant(merchantId);
        return stagedChangeService.get(merchantId, changeId);
    }
}
