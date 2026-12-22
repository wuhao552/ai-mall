package com.proactivecommerce.behavior.api;

import com.proactivecommerce.behavior.api.dto.BehaviorEventRequest;
import com.proactivecommerce.behavior.api.dto.BehaviorEventResponse;
import com.proactivecommerce.behavior.application.BehaviorEventService;
import com.proactivecommerce.common.security.ActorContext;
import io.swagger.v3.oas.annotations.tags.Tag;
import jakarta.validation.Valid;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

@RestController
@RequestMapping("/api/v1")
@Tag(name = "行为事件")
public class BehaviorEventController {

    private final BehaviorEventService behaviorEventService;

    public BehaviorEventController(BehaviorEventService behaviorEventService) {
        this.behaviorEventService = behaviorEventService;
    }

    @PostMapping("/events")
    public ResponseEntity<BehaviorEventResponse> record(@Valid @RequestBody BehaviorEventRequest request,
            ActorContext actor) {
        BehaviorEventResponse response = behaviorEventService.record(actor.requireCustomerId(), request);
        return ResponseEntity.accepted().body(response);
    }
}
