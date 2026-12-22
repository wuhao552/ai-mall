package com.proactivecommerce.common.security;

import com.proactivecommerce.common.api.ApiErrorCode;
import com.proactivecommerce.common.api.ApiException;
import java.util.Objects;
import java.util.UUID;

/**
 * The authenticated actor for the current request.
 *
 * <p>Business code depends on this abstraction and never reads demo identity
 * headers directly. {@code actorId} is only a claimed identity until the
 * profile-aware resolver and, once the tables exist, existence checks accept it.
 */
public record ActorContext(ActorType actorType, UUID actorId) {

    public ActorContext {
        Objects.requireNonNull(actorType, "actorType");
        Objects.requireNonNull(actorId, "actorId");
    }

    public static ActorContext customer(UUID customerId) {
        return new ActorContext(ActorType.CUSTOMER, customerId);
    }

    public static ActorContext merchant(UUID merchantId) {
        return new ActorContext(ActorType.MERCHANT, merchantId);
    }

    public boolean isCustomer() {
        return actorType == ActorType.CUSTOMER;
    }

    public boolean isMerchant() {
        return actorType == ActorType.MERCHANT;
    }

    public UUID requireCustomerId() {
        if (!isCustomer()) {
            throw new ApiException(ApiErrorCode.FORBIDDEN, "该接口仅允许消费者主体访问");
        }
        return actorId;
    }

    public UUID requireMerchantId() {
        if (!isMerchant()) {
            throw new ApiException(ApiErrorCode.FORBIDDEN, "该接口仅允许商家主体访问");
        }
        return actorId;
    }

    public void requireCustomer(UUID customerId) {
        if (!isCustomer() || !actorId.equals(customerId)) {
            throw new ApiException(ApiErrorCode.FORBIDDEN, "无权访问其他客户的数据");
        }
    }

    public void requireMerchant(UUID merchantId) {
        if (!isMerchant() || !actorId.equals(merchantId)) {
            throw new ApiException(ApiErrorCode.FORBIDDEN, "无权访问其他商家的数据");
        }
    }
}
