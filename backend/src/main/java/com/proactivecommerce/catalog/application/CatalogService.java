package com.proactivecommerce.catalog.application;

import com.proactivecommerce.catalog.api.dto.MerchantProductResponse;
import com.proactivecommerce.catalog.api.dto.MerchantVariantResponse;
import com.proactivecommerce.catalog.api.dto.ProductDetailResponse;
import com.proactivecommerce.catalog.api.dto.ProductSummaryResponse;
import com.proactivecommerce.catalog.api.dto.ProductVariantResponse;
import com.proactivecommerce.catalog.api.dto.StoreResponse;
import com.proactivecommerce.catalog.domain.Product;
import com.proactivecommerce.catalog.domain.ProductStatus;
import com.proactivecommerce.catalog.domain.ProductVariant;
import com.proactivecommerce.catalog.domain.VariantStatus;
import com.proactivecommerce.catalog.infrastructure.ProductRepository;
import com.proactivecommerce.catalog.infrastructure.ProductVariantRepository;
import com.proactivecommerce.common.api.ApiErrorCode;
import com.proactivecommerce.common.api.ApiException;
import com.proactivecommerce.common.api.CursorCodec;
import com.proactivecommerce.common.api.CursorPage;
import com.proactivecommerce.common.api.PageQuery;
import com.proactivecommerce.merchant.application.MerchantQueryService;
import com.proactivecommerce.merchant.application.StoreInfo;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.UUID;
import java.util.function.Function;
import java.util.regex.Pattern;
import java.util.stream.Collectors;
import org.springframework.data.domain.PageRequest;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

@Service
@Transactional(readOnly = true)
public class CatalogService {

    private static final Pattern CANONICAL_UUID = Pattern.compile(
            "^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$");

    private final ProductRepository productRepository;
    private final ProductVariantRepository variantRepository;
    private final MerchantQueryService merchantQueryService;

    public CatalogService(ProductRepository productRepository,
            ProductVariantRepository variantRepository,
            MerchantQueryService merchantQueryService) {
        this.productRepository = productRepository;
        this.variantRepository = variantRepository;
        this.merchantQueryService = merchantQueryService;
    }

    public CursorPage<ProductSummaryResponse> searchConsumerProducts(String q, String category,
            Integer limit, String cursor) {
        PageQuery page = PageQuery.of(limit, cursor);
        UUID cursorId = decodeCursor(page.cursor());
        String queryText = normalizeQuery(q);
        String categoryFilter = trimToNull(category);

        List<Product> results = productRepository.searchSellable(
                ProductStatus.ACTIVE,
                VariantStatus.ACTIVE,
                queryText != null,
                queryText == null ? "" : queryText,
                categoryFilter != null,
                categoryFilter == null ? "" : categoryFilter,
                cursorId,
                PageRequest.of(0, page.limit() + 1));
        boolean hasMore = results.size() > page.limit();
        List<Product> pageProducts = hasMore ? results.subList(0, page.limit()) : results;
        if (pageProducts.isEmpty()) {
            return CursorPage.of(List.of(), null);
        }

        Map<UUID, List<ProductVariant>> variantsByProduct =
                variantsByProduct(pageProducts, VariantStatus.ACTIVE);
        List<ProductSummaryResponse> items = pageProducts.stream()
                .map(product -> toSummary(product,
                        variantsByProduct.getOrDefault(product.getId(), List.of())))
                .toList();
        String nextCursor = hasMore
                ? CursorCodec.encode(pageProducts.get(pageProducts.size() - 1).getId().toString())
                : null;
        return CursorPage.of(items, nextCursor);
    }

    public ProductDetailResponse getConsumerProduct(UUID productId) {
        Product product = productRepository.findById(productId)
                .orElseThrow(CatalogService::productNotFound);
        if (product.getStatus() != ProductStatus.ACTIVE) {
            throw productNotFound();
        }
        List<ProductVariant> activeVariants =
                variantRepository.findByProductIdAndStatus(productId, VariantStatus.ACTIVE);
        if (activeVariants.stream().noneMatch(variant -> variant.getAvailableQty() > 0)) {
            throw productNotFound();
        }
        StoreInfo store = merchantQueryService.getStore(product.getMerchant().getId());
        List<ProductVariantResponse> variants = activeVariants.stream()
                .map(variant -> new ProductVariantResponse(
                        variant.getId(),
                        variant.getSku(),
                        variant.getTitle(),
                        copyAttributes(variant.getAttributes()),
                        variant.getPriceMinor(),
                        variant.getCurrency(),
                        variant.getAvailableQty() > 0))
                .toList();
        return new ProductDetailResponse(
                product.getId(),
                product.getMerchant().getId(),
                product.getTitle(),
                product.getCategory(),
                product.getDescription(),
                copyAttributes(product.getAttributes()),
                ProductImageMapper.toResponses(product.getImages()),
                variants,
                new StoreResponse(store.id(), store.name(), store.timezone(), store.currency()));
    }

    public List<String> getConsumerCategories() {
        return productRepository.findSellableCategories(ProductStatus.ACTIVE, VariantStatus.ACTIVE);
    }

    public CursorPage<MerchantProductResponse> listMerchantProducts(UUID merchantId, String q,
            String category, String status, Integer limit, String cursor) {
        PageQuery page = PageQuery.of(limit, cursor);
        UUID cursorId = decodeCursor(page.cursor());
        String queryText = normalizeQuery(q);
        String categoryFilter = trimToNull(category);
        ProductStatus statusFilter = parseStatus(status);

        List<Product> results = productRepository.searchForMerchant(
                merchantId,
                statusFilter != null,
                statusFilter == null ? ProductStatus.DRAFT : statusFilter,
                queryText != null,
                queryText == null ? "" : queryText,
                categoryFilter != null,
                categoryFilter == null ? "" : categoryFilter,
                cursorId,
                PageRequest.of(0, page.limit() + 1));
        boolean hasMore = results.size() > page.limit();
        List<Product> pageProducts = hasMore ? results.subList(0, page.limit()) : results;
        if (pageProducts.isEmpty()) {
            return CursorPage.of(List.of(), null);
        }

        Map<UUID, List<ProductVariant>> variantsByProduct = variantsByProduct(pageProducts, null);
        List<MerchantProductResponse> items = pageProducts.stream()
                .map(product -> toMerchantProduct(product,
                        variantsByProduct.getOrDefault(product.getId(), List.of())))
                .toList();
        String nextCursor = hasMore
                ? CursorCodec.encode(pageProducts.get(pageProducts.size() - 1).getId().toString())
                : null;
        return CursorPage.of(items, nextCursor);
    }

    public MerchantProductResponse getMerchantProduct(UUID merchantId, UUID productId) {
        Product product = productRepository.findById(productId)
                .orElseThrow(CatalogService::productNotFound);
        if (!product.getMerchant().getId().equals(merchantId)) {
            throw productNotFound();
        }
        List<ProductVariant> variants = variantRepository.findByProductIds(List.of(productId));
        return toMerchantProduct(product, variants);
    }

    private Map<UUID, List<ProductVariant>> variantsByProduct(List<Product> products,
            VariantStatus status) {
        List<UUID> productIds = products.stream().map(Product::getId).toList();
        List<ProductVariant> variants = status == null
                ? variantRepository.findByProductIds(productIds)
                : variantRepository.findByProductIdsAndStatus(productIds, status);
        return variants.stream().collect(Collectors.groupingBy(
                variant -> variant.getProduct().getId(),
                LinkedHashMap::new,
                Collectors.toList()));
    }

    private ProductSummaryResponse toSummary(Product product, List<ProductVariant> variants) {
        List<ProductVariant> sellableVariants = variants.stream()
                .filter(variant -> variant.getStatus() == VariantStatus.ACTIVE
                        && variant.getAvailableQty() > 0)
                .toList();
        long minPrice = sellableVariants.stream()
                .mapToLong(ProductVariant::getPriceMinor)
                .min()
                .orElse(0);
        long maxPrice = sellableVariants.stream()
                .mapToLong(ProductVariant::getPriceMinor)
                .max()
                .orElse(0);
        String currency = sellableVariants.isEmpty()
                ? product.getMerchant().getCurrency()
                : sellableVariants.get(0).getCurrency();
        return new ProductSummaryResponse(
                product.getId(),
                product.getMerchant().getId(),
                product.getTitle(),
                product.getCategory(),
                product.getDescription(),
                ProductImageMapper.toResponses(product.getImages()),
                minPrice,
                maxPrice,
                currency);
    }

    private MerchantProductResponse toMerchantProduct(Product product, List<ProductVariant> variants) {
        List<MerchantVariantResponse> variantResponses = variants.stream()
                .map(variant -> new MerchantVariantResponse(
                        variant.getId(),
                        variant.getSku(),
                        variant.getTitle(),
                        copyAttributes(variant.getAttributes()),
                        variant.getPriceMinor(),
                        variant.getCurrency(),
                        variant.getAvailableQty(),
                        variant.getSafetyStock(),
                        variant.getStatus().name(),
                        variant.getVersion()))
                .toList();
        return new MerchantProductResponse(
                product.getId(),
                product.getMerchant().getId(),
                product.getTitle(),
                product.getCategory(),
                product.getDescription(),
                copyAttributes(product.getAttributes()),
                ProductImageMapper.toResponses(product.getImages()),
                product.getStatus().name(),
                product.getVersion(),
                product.getCreatedAt(),
                product.getUpdatedAt(),
                variantResponses);
    }

    private static Map<String, Object> copyAttributes(Map<String, Object> attributes) {
        return attributes == null ? Map.of() : new LinkedHashMap<>(attributes);
    }

    private static UUID decodeCursor(String cursor) {
        String decoded = CursorCodec.decode(cursor);
        if (decoded == null) {
            return null;
        }
        if (!CANONICAL_UUID.matcher(decoded).matches()) {
            throw new ApiException(ApiErrorCode.VALIDATION_FAILED, "cursor 无效");
        }
        return UUID.fromString(decoded);
    }

    private static ProductStatus parseStatus(String status) {
        String value = trimToNull(status);
        if (value == null) {
            return null;
        }
        try {
            return ProductStatus.valueOf(value.toUpperCase(Locale.ROOT));
        } catch (IllegalArgumentException ex) {
            throw new ApiException(ApiErrorCode.VALIDATION_FAILED,
                    "status 必须是 DRAFT、ACTIVE 或 ARCHIVED");
        }
    }

    private static String normalizeQuery(String q) {
        String value = trimToNull(q);
        return value == null ? null : value.toLowerCase(Locale.ROOT);
    }

    private static String trimToNull(String value) {
        if (value == null) {
            return null;
        }
        String trimmed = value.trim();
        return trimmed.isEmpty() ? null : trimmed;
    }

    private static ApiException productNotFound() {
        return new ApiException(ApiErrorCode.NOT_FOUND, "商品不存在或当前不可售");
    }
}
