package com.proactivecommerce.customer.application;

import com.proactivecommerce.common.security.ActorSubjectVerifier;
import com.proactivecommerce.customer.infrastructure.CustomerRepository;
import com.proactivecommerce.merchant.infrastructure.MerchantRepository;
import java.util.UUID;
import org.springframework.stereotype.Component;
import org.springframework.transaction.annotation.Transactional;

@Component
@Transactional(readOnly = true)
public class DatabaseActorSubjectVerifier implements ActorSubjectVerifier {

    private final CustomerRepository customerRepository;
    private final MerchantRepository merchantRepository;

    public DatabaseActorSubjectVerifier(CustomerRepository customerRepository,
            MerchantRepository merchantRepository) {
        this.customerRepository = customerRepository;
        this.merchantRepository = merchantRepository;
    }

    @Override
    public boolean customerExists(UUID customerId) {
        return customerRepository.existsById(customerId);
    }

    @Override
    public boolean merchantExists(UUID merchantId) {
        return merchantRepository.existsById(merchantId);
    }
}
