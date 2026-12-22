package com.proactivecommerce.catalog.api;

import com.proactivecommerce.catalog.api.dto.ProductDetailResponse;
import com.proactivecommerce.catalog.api.dto.ProductSummaryResponse;
import com.proactivecommerce.catalog.application.CatalogService;
import com.proactivecommerce.common.api.CursorPage;
import com.proactivecommerce.common.security.ActorContext;
import io.swagger.v3.oas.annotations.tags.Tag;
import java.util.List;
import java.util.UUID;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;

@RestController
@RequestMapping("/api/v1/catalog")
@Tag(name = "消费者商品目录")
public class ConsumerCatalogController {

    private final CatalogService catalogService;

    public ConsumerCatalogController(CatalogService catalogService) {
        this.catalogService = catalogService;
    }

    @GetMapping("/products")
    public CursorPage<ProductSummaryResponse> search(
            @RequestParam(required = false) String q,
            @RequestParam(required = false) String category,
            @RequestParam(required = false) Integer limit,
            @RequestParam(required = false) String cursor,
            ActorContext actor) {
        actor.requireCustomerId();
        return catalogService.searchConsumerProducts(q, category, limit, cursor);
    }

    @GetMapping("/products/{productId}")
    public ProductDetailResponse detail(@PathVariable UUID productId, ActorContext actor) {
        actor.requireCustomerId();
        return catalogService.getConsumerProduct(productId);
    }

    @GetMapping("/categories")
    public List<String> categories(ActorContext actor) {
        actor.requireCustomerId();
        return catalogService.getConsumerCategories();
    }
}
