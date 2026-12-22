package com.proactivecommerce.customer.application;

import com.proactivecommerce.common.api.ApiErrorCode;
import com.proactivecommerce.common.api.ApiException;
import com.proactivecommerce.common.api.FieldViolation;
import com.proactivecommerce.common.outbox.OutboxService;
import com.proactivecommerce.common.security.ActorContext;
import com.proactivecommerce.customer.api.dto.ConsentResponse;
import com.proactivecommerce.customer.api.dto.ConsentUpdateRequest;
import com.proactivecommerce.customer.api.dto.CustomerContextResponse;
import com.proactivecommerce.customer.api.dto.MeResponse;
import com.proactivecommerce.customer.domain.Customer;
import com.proactivecommerce.customer.infrastructure.CustomerRepository;
import com.proactivecommerce.merchant.application.MerchantQueryService;
import com.proactivecommerce.merchant.application.StoreInfo;
import java.time.Instant;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.UUID;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

@Service
public class CustomerService {

    private static final String CONSENT_PURPOSE = "proactive_outreach";
    private static final String CONSENT_CHANNEL = "in_app";

    private final CustomerRepository customerRepository;
    private final MerchantQueryService merchantQueryService;
    private final OutboxService outboxService;

    public CustomerService(CustomerRepository customerRepository,
            MerchantQueryService merchantQueryService,
            OutboxService outboxService) {
        this.customerRepository = customerRepository;
        this.merchantQueryService = merchantQueryService;
        this.outboxService = outboxService;
    }

    @Transactional(readOnly = true)
    public MeResponse getMe(ActorContext actor) {
        if (actor.isCustomer()) {
            Customer customer = loadCustomer(actor.requireCustomerId());
            StoreInfo store = merchantQueryService.getStore(customer.getMerchant().getId());
            return new MeResponse(
                    "CUSTOMER",
                    customer.getId(),
                    customer.getMerchant().getId(),
                    customer.getDisplayName(),
                    customer.getLocale(),
                    customer.getTimezone(),
                    store.currency());
        }
        StoreInfo store = merchantQueryService.getStore(actor.requireMerchantId());
        return new MeResponse(
                "MERCHANT",
                store.id(),
                store.id(),
                store.name(),
                null,
                store.timezone(),
                store.currency());
    }

    @Transactional(readOnly = true)
    public ConsentResponse getConsent(UUID customerId) {
        return consentResponse(loadCustomer(customerId));
    }

    @Transactional(readOnly = true)
    public UUID getMerchantId(UUID customerId) {
        return loadCustomer(customerId).getMerchant().getId();
    }

    @Transactional(readOnly = true)
    public CustomerContextResponse getCustomerContext(UUID customerId) {
        Customer customer = loadCustomer(customerId);
        return new CustomerContextResponse(
                customer.getId(),
                customer.getMerchant().getId(),
                customer.getDisplayName(),
                customer.getLocale(),
                customer.getTimezone(),
                consentResponse(customer));
    }

    @Transactional
    public ConsentResponse updateConsent(UUID customerId, ConsentUpdateRequest request) {
        validateConsentRequest(request);
        Customer customer = loadCustomer(customerId);
        boolean granted = request.granted();
        if (customer.isProactiveOptIn() != granted) {
            Instant now = Instant.now();
            customer.setProactiveOptIn(granted);
            customer.setProactiveOptInUpdatedAt(now);
            customerRepository.save(customer);

            Map<String, Object> data = new LinkedHashMap<>();
            data.put("customerId", customer.getId());
            data.put("purpose", request.purpose());
            data.put("channel", request.channel());
            data.put("granted", granted);
            data.put("updatedAt", now);
            outboxService.append(
                    "customer.consent.updated",
                    customer.getMerchant().getId(),
                    customer.getId(),
                    data);
        }
        return consentResponse(customer);
    }

    private Customer loadCustomer(UUID customerId) {
        return customerRepository.findById(customerId)
                .orElseThrow(() -> new ApiException(ApiErrorCode.NOT_FOUND, "客户不存在"));
    }

    private static ConsentResponse consentResponse(Customer customer) {
        return new ConsentResponse(
                CONSENT_PURPOSE,
                CONSENT_CHANNEL,
                customer.isProactiveOptIn(),
                customer.getProactiveOptInUpdatedAt());
    }

    private static void validateConsentRequest(ConsentUpdateRequest request) {
        if (request == null) {
            throw new ApiException(ApiErrorCode.VALIDATION_FAILED, "请求体不能为空");
        }
        List<FieldViolation> errors = new ArrayList<>();
        if (!CONSENT_PURPOSE.equals(request.purpose())) {
            errors.add(new FieldViolation("purpose", "仅支持 proactive_outreach"));
        }
        if (!CONSENT_CHANNEL.equals(request.channel())) {
            errors.add(new FieldViolation("channel", "仅支持 in_app"));
        }
        if (request.granted() == null) {
            errors.add(new FieldViolation("granted", "不能为空"));
        }
        if (!errors.isEmpty()) {
            throw ApiException.validation(
                    "当前只支持 purpose=proactive_outreach、channel=in_app 的主动触达同意",
                    errors);
        }
    }
}
