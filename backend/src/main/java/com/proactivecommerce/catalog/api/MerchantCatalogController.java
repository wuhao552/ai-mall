package com.proactivecommerce.catalog.api;

import com.proactivecommerce.catalog.api.dto.MerchantProductResponse;
import com.proactivecommerce.catalog.application.CatalogService;
import com.proactivecommerce.common.api.CursorPage;
import com.proactivecommerce.common.security.ActorContext;
import io.swagger.v3.oas.annotations.tags.Tag;
import java.util.UUID;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;

@RestController
@RequestMapping("/api/v1/merchant")
@Tag(name = "商家商品目录")
public class MerchantCatalogController {

    private final CatalogService catalogService;

    public MerchantCatalogController(CatalogService catalogService) {
        this.catalogService = catalogService;
    }

    @GetMapping("/catalog/products")
    public CursorPage<MerchantProductResponse> list(
            @RequestParam(required = false) String q,
            @RequestParam(required = false) String category,
            @RequestParam(required = false) String status,
            @RequestParam(required = false) Integer limit,
            @RequestParam(required = false) String cursor,
            ActorContext actor) {
        return catalogService.listMerchantProducts(
                actor.requireMerchantId(), q, category, status, limit, cursor);
    }

    @GetMapping("/catalog/products/{productId}")
    public MerchantProductResponse detail(@PathVariable UUID productId, ActorContext actor) {
        return catalogService.getMerchantProduct(actor.requireMerchantId(), productId);
    }
}
