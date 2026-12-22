package com.proactivecommerce.merchant.infrastructure;

import com.proactivecommerce.merchant.domain.Merchant;
import java.util.UUID;
import org.springframework.data.jpa.repository.JpaRepository;

public interface MerchantRepository extends JpaRepository<Merchant, UUID> {
}
