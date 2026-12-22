package com.proactivecommerce.catalog.application;

import static org.assertj.core.api.Assertions.assertThat;
import static org.junit.jupiter.api.Assertions.assertThrows;

import com.proactivecommerce.catalog.api.dto.ProductImageResponse;
import java.util.List;
import java.util.Map;
import org.junit.jupiter.api.Test;

class ProductImageMapperTest {

    @Test
    void mapsStoredKeyToServerGeneratedMediaUrl() {
        List<ProductImageResponse> images = ProductImageMapper.toResponses(List.of(
                Map.of("key", "products/coffee-machine.webp", "alt", "咖啡机", "width", 682, "height", 512)));

        assertThat(images).containsExactly(
                new ProductImageResponse("/media/products/coffee-machine.webp", "咖啡机", 682, 512));
    }

    @Test
    void allowsMissingOptionalMetadata() {
        List<ProductImageResponse> images = ProductImageMapper.toResponses(List.of(
                Map.of("key", "products/image.webp")));

        assertThat(images).containsExactly(
                new ProductImageResponse("/media/products/image.webp", "", null, null));
    }

    @Test
    void rejectsExternalUrlsTraversalAndMissingKeys() {
        assertThatThrownByKey("https://example.com/image.webp");
        assertThatThrownByKey("products/../../secret.webp");
        assertThatThrownByKey("/absolute/image.webp");
        assertThatThrownByKey("products//image.webp");
        assertThatThrownByKey("");
    }

    @Test
    void rejectsMissingKeyAndNonNumericDimension() {
        assertThrows(IllegalStateException.class,
                () -> ProductImageMapper.toResponses(List.of(Map.of("alt", "无 key"))));
        assertThrows(IllegalStateException.class,
                () -> ProductImageMapper.toResponses(List.of(
                        Map.of("key", "products/image.webp", "width", "wide"))));
    }

    private static void assertThatThrownByKey(String key) {
        assertThrows(IllegalStateException.class,
                () -> ProductImageMapper.toResponses(List.of(Map.of("key", key))));
    }
}
