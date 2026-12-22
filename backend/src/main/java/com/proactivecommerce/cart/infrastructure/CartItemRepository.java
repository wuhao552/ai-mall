package com.proactivecommerce.cart.infrastructure;

import com.proactivecommerce.cart.domain.CartItem;
import java.util.List;
import java.util.Optional;
import java.util.UUID;
import org.springframework.data.jpa.repository.JpaRepository;

public interface CartItemRepository extends JpaRepository<CartItem, UUID> {

    List<CartItem> findByCustomerIdOrderByCreatedAtAscIdAsc(UUID customerId);

    Optional<CartItem> findByIdAndCustomerId(UUID id, UUID customerId);

    Optional<CartItem> findByCustomerIdAndVariantId(UUID customerId, UUID variantId);

    long deleteByCustomerId(UUID customerId);
}
