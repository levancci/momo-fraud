"""Normalized models. Business logic only ever sees these (never raw sandbox JSON)."""
from __future__ import annotations

import uuid
from datetime import datetime, timezone
from enum import Enum

from pydantic import BaseModel, Field


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def new_id() -> str:
    return uuid.uuid4().hex


class Channel(str, Enum):
    customer_phone = "customer_phone"
    agent = "agent"
    api = "api"
    unknown = "unknown"


class PaymentType(str, Enum):
    p2p = "p2p"
    merchant = "merchant"
    cash_out = "cash_out"
    cash_in = "cash_in"
    request_to_pay = "request_to_pay"
    bank_transfer = "bank_transfer"
    bill = "bill"
    airtime = "airtime"
    other = "other"


class Action(str, Enum):
    allow = "allow"
    warn = "warn"
    delay = "delay"
    reject = "reject"


class ScamType(str, Enum):
    none = "none"
    reversal_scam = "reversal_scam"
    pin_phishing = "pin_phishing"
    sim_swap = "sim_swap"
    agent_fraud = "agent_fraud"
    mule_chain = "mule_chain"
    fake_promo = "fake_promo"
    request_to_pay_abuse = "request_to_pay_abuse"
    fake_merchant = "fake_merchant"
    relative_impersonation = "relative_impersonation"
    limit_splitting = "limit_splitting"
    pin_guessing = "pin_guessing"
    unknown = "unknown"


class PaymentEvent(BaseModel):
    event_id: str
    ts: datetime
    network: str | None = None
    payer: str
    payee: str
    payee_name: str | None = None
    amount: float
    currency: str = "GHS"
    payment_type: PaymentType = PaymentType.other
    channel: Channel = Channel.unknown
    payer_balance: float | None = None
    on_call_with: str | None = None
    after_delay: bool = False
    initiated_by: str | None = None
    raw: dict = Field(default_factory=dict, exclude=True)  # in memory only


class SmsEvent(BaseModel):
    event_id: str
    ts: datetime
    network: str | None = None
    sender: str
    sender_is_msisdn: bool
    recipient: str
    text: str = Field(exclude=True)  # NEVER persisted
    raw: dict = Field(default_factory=dict, exclude=True)


class CallEvent(BaseModel):
    event_id: str
    ts: datetime
    network: str | None = None
    caller: str
    callee: str
    caller_sim_registered_at: datetime | None = None
    prior_contact: bool | None = None
    caller_calls_today: int | None = None
    raw: dict = Field(default_factory=dict, exclude=True)


class MenuEvent(BaseModel):
    event_id: str
    ts: datetime
    network: str | None = None
    msisdn: str
    action: str  # pin_reset, pin_change, wrong_pin, balance_check, other
    raw: dict = Field(default_factory=dict, exclude=True)


class SmsFlags(BaseModel):
    is_credit_alert_format: bool = False
    claimed_amount: float | None = None
    claimed_counterparty: str | None = None
    is_promo_format: bool = False
    has_link: bool = False
    link_is_official: bool | None = None
    mentions_pin_or_otp: bool = False


class RuleHit(BaseModel):
    rule_id: str
    action: Action
    scam_type: ScamType
    evidence: list[str] = Field(default_factory=list)
    sources: set[str] = Field(default_factory=set)


class Decision(BaseModel):
    decision_id: str = Field(default_factory=new_id)
    decision_point: str
    event_id: str | None = None
    ts: datetime = Field(default_factory=utcnow)
    action: Action = Action.allow
    score: float = 0.0
    scam_type: ScamType = ScamType.none
    reasons: list[str] = Field(default_factory=list)
    rule_ids: list[str] = Field(default_factory=list)
    message_key: str | None = None
    message_text: str | None = None
    delay_minutes: int | None = None
    latency_ms: float = 0.0
    model_version: str | None = None


def safe_allow(decision_point: str, reason: str) -> Decision:
    """The fail-safe answer: carry on. Used on timeouts, exceptions and in capture mode."""
    return Decision(decision_point=decision_point, action=Action.allow, reasons=[reason])
