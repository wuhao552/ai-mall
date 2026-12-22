package com.proactivecommerce.catalog.application;

import com.proactivecommerce.catalog.api.dto.ProductImageResponse;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import java.util.regex.Pattern;

/**
 * Converts stored media keys into the only URL shape the API may expose.
 */
public final class ProductImageMapper {

    private static final Pattern SAFE_KEY = Pattern.compile("[A-Za-z0-9][A-Za-z0-9._/-]*");

    private ProductImageMapper() {
    }

    public static List<ProductImageResponse> toResponses(List<Map<String, Object>> images) {
        if (images == null || images.isEmpty()) {
            return List.of();
        }
        List<ProductImageResponse> responses = new ArrayList<>(images.size());
        for (Map<String, Object> image : images) {
            if (image == null) {
                throw new IllegalStateException("Product image entry must not be null");
            }
            Object keyValue = image.get("key");
            if (!(keyValue instanceof String key)) {
                throw new IllegalStateException("Product image key is missing");
            }
            responses.add(new ProductImageResponse(
                    mediaUrl(key),
                    image.get("alt") instanceof String alt ? alt : "",
                    toInteger(image.get("width")),
                    toInteger(image.get("height"))));
        }
        return List.copyOf(responses);
    }

    public static String mediaUrl(String key) {
        if (key.isBlank()
                || !SAFE_KEY.matcher(key).matches()
                || key.startsWith("/")
                || key.contains("..")
                || key.contains("//")) {
            throw new IllegalStateException("Product image key is not a safe relative media key");
        }
        return "/media/" + key;
    }

    private static Integer toInteger(Object value) {
        if (value == null) {
            return null;
        }
        if (value instanceof Number number) {
            return number.intValue();
        }
        throw new IllegalStateException("Product image dimension must be numeric");
    }
}
