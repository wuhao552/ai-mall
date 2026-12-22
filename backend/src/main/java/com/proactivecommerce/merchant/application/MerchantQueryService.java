package com.proactivecommerce.merchant.application;

import com.proactivecommerce.common.api.ApiErrorCode;
import com.proactivecommerce.common.api.ApiException;
import com.proactivecommerce.merchant.domain.Merchant;
import com.proactivecommerce.merchant.infrastructure.MerchantRepository;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.UUID;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

@Service
@Transactional(readOnly = true)
public class MerchantQueryService {

    private final MerchantRepository merchantRepository;

    public MerchantQueryService(MerchantRepository merchantRepository) {
        this.merchantRepository = merchantRepository;
    }

    public StoreInfo getStore(UUID merchantId) {
        Merchant merchant = loadMerchant(merchantId);
        return new StoreInfo(merchant.getId(), merchant.getName(), merchant.getTimezone(), merchant.getCurrency());
    }

    public List<Map<String, Object>> getPolicies(UUID merchantId) {
        return copyPolicies(loadMerchant(merchantId).getPolicies());
    }

    public MerchantContextInfo getMerchantContext(UUID merchantId) {
        Merchant merchant = loadMerchant(merchantId);
        return new MerchantContextInfo(
                merchant.getId(),
                merchant.getName(),
                merchant.getTimezone(),
                merchant.getCurrency(),
                copyPolicies(merchant.getPolicies()));
    }

    private Merchant loadMerchant(UUID merchantId) {
        return merchantRepository.findById(merchantId)
                .orElseThrow(() -> new ApiException(ApiErrorCode.NOT_FOUND, "商家不存在"));
    }

    private static List<Map<String, Object>> copyPolicies(List<Map<String, Object>> policies) {
        if (policies == null) {
            return List.of();
        }
        List<Map<String, Object>> copies = new ArrayList<>(policies.size());
        for (Map<String, Object> policy : policies) {
            copies.add(policy == null ? null : new LinkedHashMap<>(policy));
        }
        return List.copyOf(copies);
    }
}
