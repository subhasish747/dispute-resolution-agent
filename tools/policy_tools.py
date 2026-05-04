"""
Policy engine tools exposed to CrewAI agents.
In production, replace the in-memory rules with DB/rule-engine calls.
"""
from __future__ import annotations

import json
from typing import Any

from crewai.tools import tool

# ── Embedded policy ruleset (replace with DB / rule engine in prod) ─────────
_POLICIES: dict[str, Any] = {
    "max_auto_approve_amount": 500.0,
    "max_auto_deny_amount": 5000.0,   # above this → always escalate
    "auto_approve_categories": ["duplicate_charge", "service_not_received"],
    "high_risk_categories": ["fraud", "identity_theft", "chargeback_abuse"],
    "repeat_dispute_threshold": 3,     # >3 disputes in 90d → flag
    "sla_hours": {
        "low": 72,
        "medium": 48,
        "high": 24,
        "critical": 4,
    },
    "partial_refund_categories": ["partial_service_failure", "damaged_goods"],
}


@tool("check_policy")
def check_policy(dispute_json: str) -> str:
    """
    Check a dispute dict (JSON string) against policy rules.
    Returns JSON with fields: policy_flags, recommendation, sla_hours, policy_refs.
    Input must include: category, amount, customer_dispute_count (last 90d).
    """
    try:
        dispute = json.loads(dispute_json)
    except json.JSONDecodeError as exc:
        return json.dumps({"error": f"Invalid JSON: {exc}"})

    flags: list[str] = []
    policy_refs: list[str] = []
    recommendation = "REVIEW"
    amount = float(dispute.get("amount", 0))
    category = dispute.get("category", "unknown").lower()
    dispute_count = int(dispute.get("customer_dispute_count", 0))

    # Amount checks
    if amount <= _POLICIES["max_auto_approve_amount"]:
        if category in _POLICIES["auto_approve_categories"]:
            recommendation = "APPROVE"
            policy_refs.append("POL-001: Low-value auto-approval")
    if amount > _POLICIES["max_auto_deny_amount"]:
        flags.append("high_value_escalation")
        recommendation = "ESCALATE"
        policy_refs.append("POL-002: High-value mandatory escalation")

    # Category checks
    if category in _POLICIES["high_risk_categories"]:
        flags.append("high_risk_category")
        recommendation = "ESCALATE"
        policy_refs.append("POL-003: High-risk category")

    if category in _POLICIES["partial_refund_categories"]:
        if recommendation not in ("ESCALATE",):
            recommendation = "PARTIAL"
        policy_refs.append("POL-004: Partial refund eligible")

    # Repeat dispute check
    if dispute_count > _POLICIES["repeat_dispute_threshold"]:
        flags.append("repeat_disputer")
        policy_refs.append("POL-005: Repeat disputer policy")

    # SLA
    priority = dispute.get("priority", "medium").lower()
    sla = _POLICIES["sla_hours"].get(priority, 48)

    return json.dumps({
        "policy_flags": flags,
        "recommendation": recommendation,
        "sla_hours": sla,
        "policy_refs": policy_refs,
    })


@tool("lookup_transaction")
def lookup_transaction(transaction_id: str) -> str:
    """
    Simulate a transaction DB lookup. Returns JSON with transaction details.
    In production this calls your payments DB / ledger service.
    """
    # Simulated data — keyed by transaction_id
    _TRANSACTIONS = {
        "TXN-001": {"amount": 120.00, "merchant": "AcmeCorp", "date": "2026-04-10",
                    "status": "settled", "category": "duplicate_charge"},
        "TXN-002": {"amount": 4800.00, "merchant": "GlobalShop", "date": "2026-04-25",
                    "status": "settled", "category": "fraud"},
        "TXN-003": {"amount": 350.00, "merchant": "TechBazaar", "date": "2026-04-28",
                    "status": "settled", "category": "service_not_received"},
        "TXN-004": {"amount": 75.00, "merchant": "LocalMart", "date": "2026-05-01",
                    "status": "settled", "category": "damaged_goods"},
    }
    data = _TRANSACTIONS.get(transaction_id, {"error": "Transaction not found"})
    return json.dumps(data)


@tool("get_customer_history")
def get_customer_history(customer_id: str) -> str:
    """
    Return dispute history stats for a customer (last 90 days).
    Returns JSON: dispute_count, approved_count, denied_count, total_refunded.
    """
    _HISTORY = {
        "CUST-100": {"dispute_count": 1, "approved_count": 1, "denied_count": 0,
                     "total_refunded": 120.0, "account_age_days": 720},
        "CUST-200": {"dispute_count": 5, "approved_count": 2, "denied_count": 3,
                     "total_refunded": 680.0, "account_age_days": 180},
        "CUST-300": {"dispute_count": 0, "approved_count": 0, "denied_count": 0,
                     "total_refunded": 0.0, "account_age_days": 1200},
    }
    data = _HISTORY.get(customer_id, {
        "dispute_count": 0, "approved_count": 0, "denied_count": 0,
        "total_refunded": 0.0, "account_age_days": 30,
    })
    return json.dumps(data)
