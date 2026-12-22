package com.proactivecommerce.customer.infrastructure;

import com.proactivecommerce.customer.domain.Customer;
import java.util.UUID;
import org.springframework.data.jpa.repository.JpaRepository;

public interface CustomerRepository extends JpaRepository<Customer, UUID> {
}
