package com.proactivecommerce.common.security;

import com.proactivecommerce.common.api.ApiErrorCode;
import com.proactivecommerce.common.api.ApiException;
import com.proactivecommerce.common.web.CommonHeaders;
import jakarta.servlet.http.HttpServletRequest;
import java.util.UUID;
import java.util.regex.Pattern;
import org.springframework.context.annotation.Profile;
import org.springframework.stereotype.Component;

/**
 * Local-development identity source using exactly one demo principal header.
 *
 * <p>Existence and role checks against the database are intentionally deferred
 * to the customer/behavior task that owns those tables.
 */
@Component
@Profile("local")
public class DemoActorContextResolver implements ActorContextResolver {

    private static final Pattern CANONICAL_UUID = Pattern.compile(
            "^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$");

    private final ActorSubjectVerifier subjectVerifier;

    public DemoActorContextResolver(ActorSubjectVerifier subjectVerifier) {
        this.subjectVerifier = subjectVerifier;
    }

    @Override
    public ActorContext resolve(HttpServletRequest request) {
        String customerHeader = request.getHeader(CommonHeaders.DEMO_CUSTOMER_ID);
        String merchantHeader = request.getHeader(CommonHeaders.DEMO_MERCHANT_ID);
        if (customerHeader != null && merchantHeader != null) {
            throw new ApiException(ApiErrorCode.VALIDATION_FAILED,
                    "请求只能携带 X-Demo-Customer-Id 或 X-Demo-Merchant-Id 其中之一");
        }
        if (customerHeader == null && merchantHeader == null) {
            throw new ApiException(ApiErrorCode.UNAUTHENTICATED,
                    "缺少消费者或商家主体身份请求头");
        }
        boolean customer = customerHeader != null;
        String headerName = customer ? CommonHeaders.DEMO_CUSTOMER_ID : CommonHeaders.DEMO_MERCHANT_ID;
        String raw = customer ? customerHeader : merchantHeader;
        UUID actorId = parseUuid(raw, headerName);
        if (customer) {
            if (!subjectVerifier.customerExists(actorId)) {
                throw new ApiException(ApiErrorCode.UNAUTHENTICATED, "demo 消费者主体不存在");
            }
            return ActorContext.customer(actorId);
        }
        if (!subjectVerifier.merchantExists(actorId)) {
            throw new ApiException(ApiErrorCode.UNAUTHENTICATED, "demo 商家主体不存在");
        }
        return ActorContext.merchant(actorId);
    }

    private static UUID parseUuid(String raw, String headerName) {
        String value = raw == null ? "" : raw.trim();
        if (!CANONICAL_UUID.matcher(value).matches()) {
            throw new ApiException(ApiErrorCode.VALIDATION_FAILED,
                    "请求头 " + headerName + " 必须是合法的 UUID");
        }
        return UUID.fromString(value);
    }
}
