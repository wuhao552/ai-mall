package com.proactivecommerce.inventory.api;

import com.proactivecommerce.common.api.CursorPage;
import com.proactivecommerce.common.security.ActorContext;
import com.proactivecommerce.inventory.api.dto.InventoryItemResponse;
import com.proactivecommerce.inventory.application.InventoryQueryService;
import io.swagger.v3.oas.annotations.tags.Tag;
import java.util.UUID;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;

@RestController
@RequestMapping("/internal/v1/merchants/{merchantId}")
@Tag(name = "内部库存")
public class InternalInventoryController {

    private final InventoryQueryService inventoryQueryService;

    public InternalInventoryController(InventoryQueryService inventoryQueryService) {
        this.inventoryQueryService = inventoryQueryService;
    }

    @GetMapping("/inventory")
    public CursorPage<InventoryItemResponse> list(
            @PathVariable UUID merchantId,
            @RequestParam(required = false) Integer limit,
            @RequestParam(required = false) String cursor,
            ActorContext actor) {
        actor.requireMerchant(merchantId);
        return inventoryQueryService.listInventory(merchantId, limit, cursor);
    }
}
