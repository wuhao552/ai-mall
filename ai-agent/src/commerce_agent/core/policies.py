"""主动触达策略原语。

提供同意/退订、渠道、静默时段、频控、去重、动作过期和事实新鲜度检查。
所有判断都是确定性的纯函数逻辑；时间由调用方注入，便于使用假时钟测试。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime, time, timedelta
from enum import StrEnum
from typing import Literal
from uuid import UUID
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

SubjectType = Literal["CUSTOMER", "MERCHANT"]


class PolicyReason(StrEnum):
    UNSUBSCRIBED = "UNSUBSCRIBED"
    CONSENT_MISSING = "CONSENT_MISSING"
    MERCHANT_NOTIFICATIONS_DISABLED = "MERCHANT_NOTIFICATIONS_DISABLED"
    INVALID_SUBJECT_TYPE = "INVALID_SUBJECT_TYPE"
    CHANNEL_NOT_ALLOWED = "CHANNEL_NOT_ALLOWED"
    QUIET_HOURS = "QUIET_HOURS"
    FREQUENCY_CAPPED = "FREQUENCY_CAPPED"
    DEDUPE_KEY_MISSING = "DEDUPE_KEY_MISSING"
    DUPLICATE_ACTION = "DUPLICATE_ACTION"
    ACTION_EXPIRED = "ACTION_EXPIRED"
    FACT_MISSING = "FACT_MISSING"
    FACT_STALE = "FACT_STALE"


@dataclass(frozen=True, slots=True)
class PolicyDecision:
    allowed: bool
    policy_version: str
    reason: PolicyReason | None = None
    details: dict[str, object] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if self.allowed and self.reason is not None:
            raise ValueError("允许的决定不能带有拒绝原因。")
        if not self.allowed and self.reason is None:
            raise ValueError("拒绝的决定必须带有原因。")


@dataclass(frozen=True, slots=True)
class ProactiveCandidate:
    subject_type: SubjectType
    trigger_type: str
    now: datetime
    channel: str = "in_app"
    timezone: str = "UTC"
    customer_opt_in: bool = False
    unsubscribed: bool = False
    merchant_notifications_enabled: bool = True
    sent_times: tuple[datetime, ...] = ()
    dedupe_key: str = ""
    existing_dedupe_keys: frozenset[str] = frozenset()
    expires_at: datetime | None = None
    fact_observed_at: datetime | None = None
    subject_id: UUID | None = None

    def __post_init__(self) -> None:
        if self.subject_type not in {"CUSTOMER", "MERCHANT"}:
            raise ValueError("subject_type 必须是 CUSTOMER 或 MERCHANT。")
        object.__setattr__(self, "sent_times", tuple(self.sent_times))
        object.__setattr__(self, "existing_dedupe_keys", frozenset(self.existing_dedupe_keys))


@dataclass(frozen=True, slots=True)
class ProactivePolicyConfig:
    policy_version: str = "v1"
    allowed_channels: frozenset[str] = frozenset({"in_app"})
    quiet_hours_start: time | None = time(22, 0)
    quiet_hours_end: time | None = time(8, 0)
    frequency_window: timedelta = timedelta(hours=24)
    frequency_limit: int = 3
    max_fact_age: timedelta = timedelta(hours=24)

    def __post_init__(self) -> None:
        if not self.policy_version.strip():
            raise ValueError("policy_version 不能为空。")
        channels = frozenset(self.allowed_channels)
        if not channels or any(
            not isinstance(channel, str) or not channel.strip() for channel in channels
        ):
            raise ValueError("allowed_channels 必须是非空字符串集合。")
        object.__setattr__(self, "allowed_channels", channels)
        if (self.quiet_hours_start is None) != (self.quiet_hours_end is None):
            raise ValueError("quiet_hours_start 与 quiet_hours_end 必须同时设置或同时为 None。")
        if self.frequency_window <= timedelta(0):
            raise ValueError("frequency_window 必须为正。")
        if self.frequency_limit < 1:
            raise ValueError("frequency_limit 必须至少为 1。")
        if self.max_fact_age <= timedelta(0):
            raise ValueError("max_fact_age 必须为正。")


def _require_aware(value: datetime, field_name: str) -> datetime:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError(f"{field_name} 必须是带时区的时间。")
    return value.astimezone(UTC)


@dataclass(frozen=True, slots=True)
class ProactivePolicy:
    config: ProactivePolicyConfig = field(default_factory=ProactivePolicyConfig)

    def _allow(self) -> PolicyDecision:
        return PolicyDecision(allowed=True, policy_version=self.config.policy_version)

    def _deny(self, reason: PolicyReason, **details: object) -> PolicyDecision:
        return PolicyDecision(
            allowed=False,
            policy_version=self.config.policy_version,
            reason=reason,
            details=dict(details),
        )

    def check_unsubscribe(self, candidate: ProactiveCandidate) -> PolicyDecision:
        if candidate.unsubscribed:
            return self._deny(PolicyReason.UNSUBSCRIBED)
        return self._allow()

    def check_consent(self, candidate: ProactiveCandidate) -> PolicyDecision:
        if candidate.subject_type == "CUSTOMER":
            if not candidate.customer_opt_in:
                return self._deny(PolicyReason.CONSENT_MISSING)
            return self._allow()
        if candidate.subject_type == "MERCHANT":
            if not candidate.merchant_notifications_enabled:
                return self._deny(PolicyReason.MERCHANT_NOTIFICATIONS_DISABLED)
            return self._allow()
        return self._deny(PolicyReason.INVALID_SUBJECT_TYPE)

    def check_channel(self, candidate: ProactiveCandidate) -> PolicyDecision:
        if candidate.channel not in self.config.allowed_channels:
            return self._deny(PolicyReason.CHANNEL_NOT_ALLOWED)
        return self._allow()

    def check_quiet_hours(self, candidate: ProactiveCandidate) -> PolicyDecision:
        start = self.config.quiet_hours_start
        end = self.config.quiet_hours_end
        if start is None or end is None or start == end:
            return self._allow()
        now = _require_aware(candidate.now, "now")
        try:
            zone = ZoneInfo(candidate.timezone)
        except ZoneInfoNotFoundError as exc:
            raise ValueError("timezone 不是合法的 IANA 时区。") from exc
        local_time = now.astimezone(zone).time().replace(tzinfo=None)
        is_quiet = (
            start <= local_time < end if start < end else local_time >= start or local_time < end
        )
        if is_quiet:
            return self._deny(
                PolicyReason.QUIET_HOURS,
                localTime=local_time.strftime("%H:%M:%S"),
            )
        return self._allow()

    def check_frequency(self, candidate: ProactiveCandidate) -> PolicyDecision:
        now = _require_aware(candidate.now, "now")
        window_start = now - self.config.frequency_window
        count = 0
        for sent_at in candidate.sent_times:
            sent = _require_aware(sent_at, "sent_times")
            if window_start < sent <= now:
                count += 1
        if count >= self.config.frequency_limit:
            return self._deny(
                PolicyReason.FREQUENCY_CAPPED,
                windowCount=count,
                limit=self.config.frequency_limit,
            )
        return self._allow()

    def check_dedupe(self, candidate: ProactiveCandidate) -> PolicyDecision:
        dedupe_key = candidate.dedupe_key.strip()
        if not dedupe_key:
            return self._deny(PolicyReason.DEDUPE_KEY_MISSING)
        if dedupe_key in candidate.existing_dedupe_keys:
            return self._deny(PolicyReason.DUPLICATE_ACTION)
        return self._allow()

    def check_expiry(self, candidate: ProactiveCandidate) -> PolicyDecision:
        if candidate.expires_at is None:
            return self._allow()
        now = _require_aware(candidate.now, "now")
        expires_at = _require_aware(candidate.expires_at, "expires_at")
        if now >= expires_at:
            return self._deny(PolicyReason.ACTION_EXPIRED)
        return self._allow()

    def check_freshness(self, candidate: ProactiveCandidate) -> PolicyDecision:
        if candidate.fact_observed_at is None:
            return self._deny(PolicyReason.FACT_MISSING)
        now = _require_aware(candidate.now, "now")
        observed_at = _require_aware(candidate.fact_observed_at, "fact_observed_at")
        if observed_at > now or now - observed_at > self.config.max_fact_age:
            return self._deny(PolicyReason.FACT_STALE)
        return self._allow()

    def evaluate(self, candidate: ProactiveCandidate) -> PolicyDecision:
        """按固定顺序应用全部策略，返回第一个拒绝原因。"""

        # 检查顺序是策略契约的一部分，返回的原因对应最先命中的约束。
        checks = (
            self.check_unsubscribe,
            self.check_consent,
            self.check_channel,
            self.check_quiet_hours,
            self.check_frequency,
            self.check_dedupe,
            self.check_expiry,
            self.check_freshness,
        )
        for check in checks:
            decision = check(candidate)
            if not decision.allowed:
                # 调用方会把拒绝原因持久化到动作上，供审计和前端解释使用。
                return decision
        return self._allow()
