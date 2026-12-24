package com.proactivecommerce.catalog.application;

import com.proactivecommerce.catalog.domain.Product;
import com.proactivecommerce.catalog.infrastructure.ProductRepository;
import com.proactivecommerce.common.api.ApiErrorCode;
import com.proactivecommerce.common.api.ApiException;
import java.util.LinkedHashMap;
import java.util.Map;
import java.util.Objects;
import java.util.UUID;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

/**
 * Version-checked product metadata changes for the approval executor.
 *
 * <p>This service is intentionally not exposed through HTTP; T-09 calls it inside
 * the same transaction that applies an approved staged change.
 */
@Service
public class ProductAdminService {

    private final ProductRepository productRepository;

    public ProductAdminService(ProductRepository productRepository) {
        this.productRepository = productRepository;
    }

    // ########################################################################
    // 商品资料更新：ProductAdminService.updateProduct
    // 调用前提：人工批准待审批变更后，由 StagedChangeService 在审批事务中调用
    // 核心约束：校验商家归属和目标版本，只修改方案中明确给出的字段
    // 持久化方式：通过事务内受管实体的状态变更，由 JPA 在提交时写入数据库
    // ########################################################################
    /**
     * 按审批内容更新商品资料，返回更新后的商品快照和版本号。
     *
     * <p>为什么看不见 productRepository.save？因为商品对象是通过本事务查出来的 JPA 实体，
     * 下面的 setter 直接修改这个受管对象；方法正常结束、事务提交时，JPA 会把变化写入数据库。
     */
    @Transactional
    public ProductMetadataResult updateProduct(UUID merchantId, UUID productId, int baseVersion,
            ProductMetadataUpdate update) {
        Objects.requireNonNull(update, "update");
        // 1. 加锁读取商品，防止本次修改与另一笔并发修改同时写入同一条记录。
        Product product = productRepository.findByIdForUpdate(productId)
                .orElseThrow(ProductAdminService::productNotFound);
        // 2. 检查商品确实属于当前商家，避免跨商家修改。
        if (!product.getMerchant().getId().equals(merchantId)) {
            throw productNotFound();
        }
        // 3. 检查 AI 写方案时看到的版本是否仍然有效；版本变了就不能盲目覆盖新数据。
        if (product.getVersion() != baseVersion) {
            throw new ApiException(ApiErrorCode.STALE_TARGET_VERSION,
                    "商品版本已变化，请重新读取后再试");
        }

        boolean changed = false;
        // 4. 只修改方案中明确给出的字段；为 null 的字段保持原值。
        if (update.title() != null) {
            String title = update.title().trim();
            if (title.isEmpty()) {
                throw new ApiException(ApiErrorCode.VALIDATION_FAILED, "title 不能为空");
            }
            product.setTitle(title);
            changed = true;
        }
        if (update.description() != null) {
            product.setDescription(update.description());
            changed = true;
        }
        if (update.category() != null) {
            String category = update.category().trim();
            if (category.isEmpty()) {
                throw new ApiException(ApiErrorCode.VALIDATION_FAILED, "category 不能为空");
            }
            product.setCategory(category);
            changed = true;
        }
        if (update.attributes() != null) {
            product.setAttributes(update.attributes());
            changed = true;
        }
        if (update.status() != null) {
            // status 改为 ARCHIVED 即业务上的下架，不是从数据库物理删除商品。
            product.setStatus(update.status());
            changed = true;
        }
        if (!changed) {
            throw new ApiException(ApiErrorCode.VALIDATION_FAILED, "至少需要修改一个商品字段");
        }

        // 5. 修改成功后将版本加 1，使基于旧版本创建的其他申请不能再直接套用。
        int previousVersion = product.getVersion();
        product.incrementVersion();
        return new ProductMetadataResult(
                product.getId(),
                merchantId,
                previousVersion,
                product.getVersion(),
                product.getTitle(),
                product.getDescription(),
                product.getCategory(),
                new LinkedHashMap<>(product.getAttributes()),
                product.getStatus());
    }

    private static ApiException productNotFound() {
        return new ApiException(ApiErrorCode.NOT_FOUND, "商品不存在");
    }
}
