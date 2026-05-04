"""Shared Pydantic models for dispute data."""
from __future__ import annotations

import uuid
from datetime import datetime, timezone
from enum import Enum
from typing import Any

from pydantic import BaseModel, Field


class DisputeCategory(str, Enum):
    DUPLICATE_CHARGE = "duplicate_charge"
    SERVICE_NOT_RECEIVED = "service_not_received"
    FRAUD = "fraud"
    IDENTITY_THEFT = "identity_theft"
    CHARGEBACK_ABUSE = "chargeback_abuse"
    DAMAGED_GOODS = "damaged_goods"
    PARTIAL_SERVICE_FAILURE = "partial_service_failure"
    OTHER = "other"


class Priority(str, Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class DecisionType(str, Enum):
    APPROVE = "APPROVE"
    DENY = "DENY"
    PARTIAL = "PARTIAL"
    ESCALATE = "ESCALATE"
    PENDING_HUMAN = "PENDING_HUMAN"


class DisputeInput(BaseModel):
    dispute_id: str = Field(default_factory=lambda: f"DSP-{uuid.uuid4().hex[:8].upper()}")
    customer_id: str
    transaction_id: str
    amount: float
    category: DisputeCategory
    description: str
    evidence: list[str] = Field(default_factory=list)
    priority: Priority = Priority.MEDIUM
    submitted_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    # Optional metadata
    merchant_name: str = ""
    transaction_date: str = ""
    customer_dispute_count: int = 0


class DisputeResult(BaseModel):
    dispute_id: str
    decision: DecisionType
    confidence: float
    risk_score: float
    refund_amount: float | None = None
    action_ids: list[str] = Field(default_factory=list)
    explanation_summary: str = ""
    customer_message: str = ""
    policy_refs: list[str] = Field(default_factory=list)
    resolved_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    human_reviewed: bool = False
    human_reviewer: str | None = None
    human_notes: str | None = None
