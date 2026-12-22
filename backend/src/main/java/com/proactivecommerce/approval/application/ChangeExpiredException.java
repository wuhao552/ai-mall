package com.proactivecommerce.approval.application;

import com.proactivecommerce.common.api.ApiErrorCode;
import com.proactivecommerce.common.api.ApiException;

public class ChangeExpiredException extends ApiException {

    public ChangeExpiredException() {
        super(ApiErrorCode.CONFLICT, "变更已过期");
    }
}
