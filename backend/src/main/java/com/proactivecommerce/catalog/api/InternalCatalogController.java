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

    // ########################################################################
    // 内部商品查询接口：供 AI 服务通过内部 API 调用
    // 路径规则：类上的 /internal/v1 与方法上的路径共同组成完整 URL
    // 职责划分：本层校验请求主体并转发参数，具体查询逻辑交给 CatalogService
    // 数据返回：返回应用层组装的响应对象，由 Spring 序列化为 JSON
    // ########################################################################
    /**
     * 商品搜索入口，对应 Python 客户端的 GET /internal/v1/catalog/products。
     *
     * @param q 搜索关键词，放在 URL query string 中，由 @RequestParam 接收
     * @param category 可选分类条件
     * @param limit 每页条数
     * @param cursor 分页游标
     * @param actor 当前请求主体，来自 Spring 注入，不由请求参数任意指定
     */
    @GetMapping("/catalog/products")
    public CursorPage<ProductSummaryResponse> search(
            @RequestParam(required = false) String q,
            @RequestParam(required = false) String category,
            @RequestParam(required = false) Integer limit,
            @RequestParam(required = false) String cursor,
            ActorContext actor) {
        // 先确认当前主体是客户，再把参数交给应用服务；本层不直接写数据库查询。
        actor.requireCustomerId();
        return catalogService.searchConsumerProducts(q, category, limit, cursor);
    }

    /** 单件商品详情入口，productId 来自 URL 路径，对应 @PathVariable。 */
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
