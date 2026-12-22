package com.proactivecommerce.common.api;

import static org.assertj.core.api.Assertions.assertThat;
import static org.junit.jupiter.api.Assertions.assertThrows;

import java.util.ArrayList;
import java.util.List;
import org.junit.jupiter.api.Test;

class PaginationTypesTest {

    @Test
    void pageQueryDefaultsToTwentyAndNoCursor() {
        PageQuery query = PageQuery.of(null, null);

        assertThat(query.limit()).isEqualTo(PageQuery.DEFAULT_LIMIT);
        assertThat(query.cursor()).isNull();
    }

    @Test
    void pageQueryAcceptsMaximumAndBlankCursorAsMissing() {
        PageQuery query = PageQuery.of(PageQuery.MAX_LIMIT, "   ");

        assertThat(query.limit()).isEqualTo(100);
        assertThat(query.cursor()).isNull();
    }

    @Test
    void pageQueryRejectsOutOfRangeLimits() {
        ApiException tooSmall = assertThrows(ApiException.class, () -> PageQuery.of(0, null));
        ApiException tooLarge = assertThrows(ApiException.class, () -> PageQuery.of(101, null));

        assertThat(tooSmall.getCode()).isEqualTo(ApiErrorCode.VALIDATION_FAILED);
        assertThat(tooLarge.getCode()).isEqualTo(ApiErrorCode.VALIDATION_FAILED);
    }

    @Test
    void cursorCodecRoundTripsUnicodeAndCompositeContent() {
        String raw = "价格升序|00000000-0000-0000-0000-000000000001|商品";

        String encoded = CursorCodec.encode(raw);

        assertThat(encoded).doesNotContain("价格", "|");
        assertThat(CursorCodec.decode(encoded)).isEqualTo(raw);
        assertThat(CursorCodec.decode(null)).isNull();
        assertThat(CursorCodec.decode("  ")).isNull();
    }

    @Test
    void cursorCodecRejectsMalformedCursor() {
        ApiException ex = assertThrows(ApiException.class, () -> CursorCodec.decode("***"));

        assertThat(ex.getCode()).isEqualTo(ApiErrorCode.VALIDATION_FAILED);
    }

    @Test
    void cursorPageCopiesItemsAndKeepsNullNextCursor() {
        List<String> items = new ArrayList<>(List.of("a", "b"));

        CursorPage<String> page = CursorPage.of(items, null);
        items.add("c");

        assertThat(page.items()).containsExactly("a", "b");
        assertThat(page.nextCursor()).isNull();
        assertThat(CursorPage.of(null, "next").items()).isEmpty();
    }
}
