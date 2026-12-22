package com.proactivecommerce.behavior.application;

import com.proactivecommerce.behavior.api.dto.BehaviorInterestItem;
import com.proactivecommerce.catalog.application.CatalogLookupService;
import com.proactivecommerce.catalog.application.VariantSnapshot;
import com.proactivecommerce.common.api.ApiErrorCode;
import com.proactivecommerce.common.api.ApiException;
import com.proactivecommerce.common.api.CursorCodec;
import com.proactivecommerce.common.api.CursorPage;
import com.proactivecommerce.common.api.PageQuery;
import java.sql.Timestamp;
import java.time.Instant;
import java.time.OffsetDateTime;
import java.util.ArrayList;
import java.util.List;
import java.util.UUID;
import java.util.regex.Pattern;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

/**
 * Service-only interest lookup for the proactive engine. It filters by the
 * variant's merchant and returns only customer ids and the latest event time.
 */
@Service
@Transactional(readOnly = true)
public class BehaviorInterestQueryService {

    private static final Pattern CANONICAL_UUID = Pattern.compile(
            "^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$");

    private final JdbcTemplate jdbcTemplate;
    private final CatalogLookupService catalogLookupService;

    public BehaviorInterestQueryService(JdbcTemplate jdbcTemplate,
            CatalogLookupService catalogLookupService) {
        this.jdbcTemplate = jdbcTemplate;
        this.catalogLookupService = catalogLookupService;
    }

    public CursorPage<BehaviorInterestItem> query(UUID variantId, Instant since, Integer limit,
            String cursor) {
        if (since == null) {
            throw new ApiException(ApiErrorCode.VALIDATION_FAILED, "since 不能为空");
        }
        VariantSnapshot variant = catalogLookupService.getVariant(variantId);
        PageQuery page = PageQuery.of(limit, cursor);
        InterestCursor decodedCursor = decodeCursor(page.cursor());

        StringBuilder sql = new StringBuilder("""
                SELECT customer_id, MAX(occurred_at) AS last_occurred_at
                FROM events
                WHERE event_type = 'behavior.event.recorded'
                  AND merchant_id = ?::uuid
                  AND customer_id IS NOT NULL
                  AND occurred_at >= ?
                  AND payload->>'variantId' = ?
                  AND payload->>'eventType' IN ('product_viewed', 'cart_item_added')
                """);
        List<Object> args = new ArrayList<>();
        args.add(variant.merchantId().toString());
        args.add(Timestamp.from(since));
        args.add(variantId.toString());
        sql.append(" GROUP BY customer_id");
        if (decodedCursor != null) {
            sql.append(" HAVING (MAX(occurred_at) < ? OR (MAX(occurred_at) = ? AND customer_id < ?::uuid))");
            args.add(Timestamp.from(decodedCursor.lastOccurredAt()));
            args.add(Timestamp.from(decodedCursor.lastOccurredAt()));
            args.add(decodedCursor.customerId().toString());
        }
        sql.append(" ORDER BY last_occurred_at DESC, customer_id DESC LIMIT ?");
        args.add(page.limit() + 1);

        List<BehaviorInterestItem> rows = jdbcTemplate.query(sql.toString(),
                (resultSet, rowNum) -> new BehaviorInterestItem(
                        UUID.fromString(resultSet.getString("customer_id")),
                        resultSet.getObject("last_occurred_at", OffsetDateTime.class).toInstant()),
                args.toArray());
        boolean hasMore = rows.size() > page.limit();
        List<BehaviorInterestItem> items = hasMore ? rows.subList(0, page.limit()) : rows;
        String nextCursor = null;
        if (hasMore) {
            BehaviorInterestItem last = items.get(items.size() - 1);
            nextCursor = CursorCodec.encode(last.lastOccurredAt() + "|" + last.customerId());
        }
        return CursorPage.of(items, nextCursor);
    }

    private static InterestCursor decodeCursor(String cursor) {
        String decoded = CursorCodec.decode(cursor);
        if (decoded == null) {
            return null;
        }
        int separator = decoded.lastIndexOf('|');
        if (separator <= 0 || separator == decoded.length() - 1) {
            throw invalidCursor();
        }
        String instantText = decoded.substring(0, separator);
        String idText = decoded.substring(separator + 1);
        if (!CANONICAL_UUID.matcher(idText).matches()) {
            throw invalidCursor();
        }
        try {
            return new InterestCursor(Instant.parse(instantText), UUID.fromString(idText));
        } catch (RuntimeException ex) {
            throw invalidCursor();
        }
    }

    private static ApiException invalidCursor() {
        return new ApiException(ApiErrorCode.VALIDATION_FAILED, "cursor 无效");
    }

    private record InterestCursor(Instant lastOccurredAt, UUID customerId) {
    }
}
