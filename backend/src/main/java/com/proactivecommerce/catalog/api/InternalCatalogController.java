package com.proactivecommerce.catalog.api;

import com.proactivecommerce.catalog.api.dto.MerchantProductResponse;
import com.proactivecommerce.catalog.api.dto.ProductDetailResponse;
import com.proactivecommerce.catalog.api.dto.ProductSummaryResponse;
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

/**
 * Internal tool-facing catalog reads. The service-token interceptor protects the
 * whole {@code /internal/v1/**} namespace; actor requirements are checked here.
 */
@RestController
@RequestMapping("/internal/v1")
@Tag(name = "内部商品目录")
public class InternalCatalogController {

    private final CatalogService catalogService;

    public InternalCatalogController(CatalogService catalogService) {
        this.catalogService = catalogService;
    }

    @GetMapping("/catalog/products")
    public CursorPage<ProductSummaryResponse> search(
            @RequestParam(required = false) String q,
            @RequestParam(required = false) String category,
            @RequestParam(required = false) Integer limit,
            @RequestParam(required = false) String cursor,
            ActorContext actor) {
        actor.requireCustomerId();
        return catalogService.searchConsumerProducts(q, category, limit, cursor);
    }

    @GetMapping("/catalog/products/{productId}")
    public ProductDetailResponse detail(@PathVariable UUID productId, ActorContext actor) {
        actor.requireCustomerId();
        return catalogService.getConsumerProduct(productId);
    }

    @GetMapping("/merchants/{merchantId}/catalog/products")
    public CursorPage<MerchantProductResponse> listMerchantProducts(
            @PathVariable UUID merchantId,
            @RequestParam(required = false) String q,
            @RequestParam(required = false) String category,
            @RequestParam(required = false) String status,
            @RequestParam(required = false) Integer limit,
            @RequestParam(required = false) String cursor,
            ActorContext actor) {
        actor.requireMerchant(merchantId);
        return catalogService.listMerchantProducts(merchantId, q, category, status, limit, cursor);
    }

    @GetMapping("/merchants/{merchantId}/catalog/products/{productId}")
    public MerchantProductResponse merchantProductDetail(
            @PathVariable UUID merchantId, @PathVariable UUID productId, ActorContext actor) {
        actor.requireMerchant(merchantId);
        return catalogService.getMerchantProduct(merchantId, productId);
    }
}
