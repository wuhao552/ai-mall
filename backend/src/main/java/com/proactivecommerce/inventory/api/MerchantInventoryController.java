package com.proactivecommerce.inventory.api;

import com.proactivecommerce.common.api.CursorPage;
import com.proactivecommerce.common.security.ActorContext;
import com.proactivecommerce.inventory.api.dto.InventoryItemResponse;
import com.proactivecommerce.inventory.application.InventoryQueryService;
import io.swagger.v3.oas.annotations.tags.Tag;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;

@RestController
@RequestMapping("/api/v1/merchant")
@Tag(name = "商家库存")
public class MerchantInventoryController {

    private final InventoryQueryService inventoryQueryService;

    public MerchantInventoryController(InventoryQueryService inventoryQueryService) {
        this.inventoryQueryService = inventoryQueryService;
    }

    @GetMapping("/inventory")
    public CursorPage<InventoryItemResponse> list(
            @RequestParam(required = false) Integer limit,
            @RequestParam(required = false) String cursor,
            ActorContext actor) {
        return inventoryQueryService.listInventory(actor.requireMerchantId(), limit, cursor);
    }
}
