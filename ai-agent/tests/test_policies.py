from datetime import UTC, datetime, time, timedelta
from uuid import uuid4

import pytest

from commerce_agent.core.policies import (
    PolicyReason,
    ProactiveCandidate,
    ProactivePolicy,
    ProactivePolicyConfig,
)


def _now() -> datetime:
    return datetime(2026, 12, 22, 2, 0, tzinfo=UTC)


def _candidate(**overrides: object) -> ProactiveCandidate:
    now = _now()
    values: dict[str, object] = {
        "subject_type": "CUSTOMER",
        "trigger_type": "price_changed",
        "subject_id": uuid4(),
        "now": now,
        "channel": "in_app",
        "timezone": "Asia/Shanghai",
        "customer_opt_in": True,
        "sent_times": (),
        "dedupe_key": "price:variant-1:2026-12-22",
        "existing_dedupe_keys": frozenset(),
        "expires_at": now + timedelta(hours=1),
        "fact_observed_at": now - timedelta(hours=1),
    }
    values.update(overrides)
    return ProactiveCandidate(**values)  # type: ignore[arg-type]


def test_baseline_customer_and_merchant_candidates_pass() -> None:
    policy = ProactivePolicy()

    customer = policy.evaluate(_candidate())
    assert customer.allowed
    assert customer.reason is None
    assert customer.policy_version == "v1"

    merchant = policy.evaluate(
        _candidate(
            subject_type="MERCHANT",
            customer_opt_in=False,
            merchant_notifications_enabled=True,
            now=datetime(2026, 12, 22, 12, 0, tzinfo=UTC),
            expires_at=datetime(2026, 12, 22, 13, 0, tzinfo=UTC),
            fact_observed_at=datetime(2026, 12, 22, 11, 0, tzinfo=UTC),
        )
    )
    assert merchant.allowed


def test_consent_unsubscribe_and_merchant_notification_rules() -> None:
    policy = ProactivePolicy()
    assert policy.evaluate(_candidate(customer_opt_in=False)).reason == PolicyReason.CONSENT_MISSING
    assert policy.evaluate(_candidate(unsubscribed=True)).reason == PolicyReason.UNSUBSCRIBED
    assert (
        policy.evaluate(
            _candidate(
                subject_type="MERCHANT",
                customer_opt_in=False,
                merchant_notifications_enabled=False,
            )
        ).reason
        == PolicyReason.MERCHANT_NOTIFICATIONS_DISABLED
    )
    assert (
        policy.evaluate(
            _candidate(
                subject_type="MERCHANT",
                customer_opt_in=False,
                unsubscribed=True,
            )
        ).reason
        == PolicyReason.UNSUBSCRIBED
    )


def test_channel_quiet_hours_boundaries_and_timezone_conversion() -> None:
    policy = ProactivePolicy()
    assert policy.evaluate(_candidate(channel="email")).reason == PolicyReason.CHANNEL_NOT_ALLOWED

    quiet = policy.evaluate(_candidate(now=datetime(2026, 12, 22, 14, 30, tzinfo=UTC)))
    assert quiet.reason == PolicyReason.QUIET_HOURS
    assert quiet.details["localTime"] == "22:30:00"

    assert (
        policy.evaluate(_candidate(now=datetime(2026, 12, 22, 14, 0, tzinfo=UTC))).reason
        == PolicyReason.QUIET_HOURS
    )
    assert policy.check_quiet_hours(
        _candidate(now=datetime(2026, 12, 22, 0, 0, tzinfo=UTC))
    ).allowed

    summer = datetime(2026, 7, 1, 2, 30, tzinfo=UTC)
    winter = datetime(2026, 12, 22, 2, 30, tzinfo=UTC)
    assert (
        policy.check_quiet_hours(
            _candidate(
                now=summer,
                timezone="America/New_York",
                expires_at=summer + timedelta(hours=1),
                fact_observed_at=summer - timedelta(hours=1),
            )
        ).reason
        == PolicyReason.QUIET_HOURS
    )
    assert policy.check_quiet_hours(
        _candidate(
            now=winter,
            timezone="America/New_York",
            expires_at=winter + timedelta(hours=1),
            fact_observed_at=winter - timedelta(hours=1),
        )
    ).allowed

    no_quiet = ProactivePolicy(ProactivePolicyConfig(quiet_hours_start=None, quiet_hours_end=None))
    assert no_quiet.check_quiet_hours(
        _candidate(now=datetime(2026, 12, 22, 14, 30, tzinfo=UTC))
    ).allowed


def test_frequency_cap_window_boundaries_and_legacy_events() -> None:
    now = _now()
    config = ProactivePolicyConfig(frequency_window=timedelta(hours=24), frequency_limit=2)
    policy = ProactivePolicy(config)
    exactly_window_old = now - timedelta(hours=24)
    recent = now - timedelta(hours=1)

    assert policy.check_frequency(
        _candidate(
            now=now,
            sent_times=(exactly_window_old, recent),
        )
    ).allowed
    capped = policy.check_frequency(
        _candidate(now=now, sent_times=(recent, now - timedelta(hours=2)))
    )
    assert capped.reason == PolicyReason.FREQUENCY_CAPPED
    assert capped.details["windowCount"] == 2
    assert policy.check_frequency(
        _candidate(now=now, sent_times=(now + timedelta(hours=1),))
    ).allowed


def test_dedupe_expiry_and_freshness() -> None:
    now = _now()
    policy = ProactivePolicy()
    assert (
        policy.check_dedupe(
            _candidate(now=now, existing_dedupe_keys=frozenset({"price:variant-1:2026-12-22"}))
        ).reason
        == PolicyReason.DUPLICATE_ACTION
    )
    assert (
        policy.check_dedupe(_candidate(now=now, dedupe_key="  ")).reason
        == PolicyReason.DEDUPE_KEY_MISSING
    )

    assert (
        policy.check_expiry(_candidate(now=now, expires_at=now)).reason
        == PolicyReason.ACTION_EXPIRED
    )
    assert policy.check_expiry(_candidate(now=now, expires_at=now + timedelta(seconds=1))).allowed

    assert (
        policy.check_freshness(_candidate(now=now, fact_observed_at=None)).reason
        == PolicyReason.FACT_MISSING
    )
    stale = policy.check_freshness(_candidate(now=now, fact_observed_at=now - timedelta(hours=25)))
    assert stale.reason == PolicyReason.FACT_STALE
    assert policy.check_freshness(
        _candidate(now=now, fact_observed_at=now - timedelta(hours=24))
    ).allowed


def test_policy_version_ordering_and_awareness_validation() -> None:
    custom = ProactivePolicy(ProactivePolicyConfig(policy_version="v2"))
    denied = custom.evaluate(
        _candidate(
            customer_opt_in=False,
            unsubscribed=False,
            existing_dedupe_keys=frozenset({"price:variant-1:2026-12-22"}),
        )
    )
    assert denied.reason == PolicyReason.CONSENT_MISSING
    assert denied.policy_version == "v2"

    with pytest.raises(ValueError):
        ProactivePolicy(ProactivePolicyConfig(quiet_hours_start=time(22, 0), quiet_hours_end=None))
    with pytest.raises(ValueError):
        ProactivePolicy(ProactivePolicyConfig(frequency_limit=0))
    with pytest.raises(ValueError):
        ProactivePolicy().check_quiet_hours(_candidate(now=datetime(2026, 12, 22, 14, 30)))
    with pytest.raises(ValueError):
        ProactivePolicy().check_quiet_hours(_candidate(timezone="Not/AZone"))
