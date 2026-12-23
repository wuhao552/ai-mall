package com.proactivecommerce.approval.api;

import com.proactivecommerce.approval.api.dto.CreateStagedChangeRequest;
import com.proactivecommerce.approval.api.dto.StagedChangeDecisionRequest;
import com.proactivecommerce.approval.api.dto.StagedChangeDetailResponse;
import com.proactivecommerce.approval.api.dto.StagedChangeSummaryResponse;
import com.proactivecommerce.approval.application.StagedChangeCreateResult;
import com.proactivecommerce.approval.application.StagedChangeService;
import com.proactivecommerce.approval.domain.RequestedByType;
import com.proactivecommerce.common.api.ApiErrorCode;
import com.proactivecommerce.common.api.ApiException;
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

@RestController
@RequestMapping("/api/v1/merchant/changes")
@Tag(name = "商家变更与审批")
public class StagedChangeController {

    private final StagedChangeService stagedChangeService;

    public StagedChangeController(StagedChangeService stagedChangeService) {
        this.stagedChangeService = stagedChangeService;
    }

    @PostMapping
    public ResponseEntity<StagedChangeDetailResponse> create(
            @Valid @RequestBody CreateStagedChangeRequest request,
            @RequestHeader(value = CommonHeaders.IDEMPOTENCY_KEY, required = false) String idempotencyKey,
            ActorContext actor) {
        UUID merchantId = actor.requireMerchantId();
        StagedChangeCreateResult result = stagedChangeService.create(
                merchantId, RequestedByType.HUMAN, merchantId, idempotencyKey, request);
        return ResponseEntity.status(result.created() ? HttpStatus.CREATED : HttpStatus.OK)
                .body(result.change());
    }

    @GetMapping
    public CursorPage<StagedChangeSummaryResponse> list(
            @RequestParam(required = false) String status,
            @RequestParam(required = false) Integer limit,
            @RequestParam(required = false) String cursor,
            ActorContext actor) {
        return stagedChangeService.list(actor.requireMerchantId(), status, limit, cursor);
    }

    @GetMapping("/{changeId}")
    public StagedChangeDetailResponse get(@PathVariable UUID changeId, ActorContext actor) {
        return stagedChangeService.get(actor.requireMerchantId(), changeId);
    }

    @PostMapping("/{changeId}/approve")
    public StagedChangeDetailResponse approve(@PathVariable UUID changeId,
            @RequestHeader(value = CommonHeaders.IDEMPOTENCY_KEY, required = false) String idempotencyKey,
            @RequestHeader(value = CommonHeaders.INTERNAL_TOKEN, required = false) String internalToken,
            @Valid @RequestBody(required = false) StagedChangeDecisionRequest request,
            ActorContext actor) {
        rejectInternalToken(internalToken);
        return stagedChangeService.approve(
                actor.requireMerchantId(), changeId, idempotencyKey, request == null ? null : request.note());
    }

    @PostMapping("/{changeId}/reject")
    public StagedChangeDetailResponse reject(@PathVariable UUID changeId,
            @RequestHeader(value = CommonHeaders.IDEMPOTENCY_KEY, required = false) String idempotencyKey,
            @RequestHeader(value = CommonHeaders.INTERNAL_TOKEN, required = false) String internalToken,
            @Valid @RequestBody(required = false) StagedChangeDecisionRequest request,
            ActorContext actor) {
        rejectInternalToken(internalToken);
        return stagedChangeService.reject(
                actor.requireMerchantId(), changeId, idempotencyKey, request == null ? null : request.note());
    }

    /** Prevents an internal service token from turning this human console API into an Agent approval path. */
    private static void rejectInternalToken(String internalToken) {
        if (internalToken != null && !internalToken.isBlank()) {
            throw new ApiException(ApiErrorCode.FORBIDDEN, "内部服务令牌不能用于批准或拒绝");
        }
    }
}
