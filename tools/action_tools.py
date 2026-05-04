"""
Action execution tools: refunds, escalations, notifications.
Each action is idempotent (uses dispute_id as idempotency key) and audit-logged.
"""
from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone

from crewai.tools import tool

from governance.audit_trail import log_event

# In-memory action log simulates calls to downstream services
_EXECUTED_ACTIONS: dict[str, dict] = {}


@tool("execute_refund")
def execute_refund(refund_request_json: str) -> str:
    """
    Issue a full or partial refund.
    Input JSON: { dispute_id, customer_id, amount, refund_type: full|partial, reason }
    Returns JSON: { success, refund_id, status, message }
    """
    try:
        req = json.loads(refund_request_json)
    except json.JSONDecodeError as exc:
        return json.dumps({"success": False, "error": str(exc)})

    dispute_id = req.get("dispute_id", "unknown")
    idempotency_key = f"refund:{dispute_id}"

    if idempotency_key in _EXECUTED_ACTIONS:
        return json.dumps({**_EXECUTED_ACTIONS[idempotency_key], "idempotent_replay": True})

    refund_id = f"REF-{uuid.uuid4().hex[:8].upper()}"
    result = {
        "success": True,
        "refund_id": refund_id,
        "status": "PROCESSED",
        "amount": req.get("amount"),
        "refund_type": req.get("refund_type", "full"),
        "message": f"Refund {refund_id} processed for dispute {dispute_id}.",
        "processed_at": datetime.now(timezone.utc).isoformat(),
    }
    _EXECUTED_ACTIONS[idempotency_key] = result

    log_event(
        dispute_id=dispute_id,
        actor="action_execution_agent",
        event_type="REFUND_EXECUTED",
        payload=result,
        outcome="SUCCESS",
    )
    return json.dumps(result)


@tool("escalate_dispute")
def escalate_dispute(escalation_json: str) -> str:
    """
    Escalate a dispute to a human review queue.
    Input JSON: { dispute_id, reason, priority, assigned_team }
    Returns JSON: { success, ticket_id, queue, eta_hours }
    """
    try:
        req = json.loads(escalation_json)
    except json.JSONDecodeError as exc:
        return json.dumps({"success": False, "error": str(exc)})

    dispute_id = req.get("dispute_id", "unknown")
    ticket_id = f"ESC-{uuid.uuid4().hex[:8].upper()}"
    priority = req.get("priority", "medium").upper()
    eta_map = {"CRITICAL": 4, "HIGH": 24, "MEDIUM": 48, "LOW": 72}
    eta = eta_map.get(priority, 48)

    result = {
        "success": True,
        "ticket_id": ticket_id,
        "queue": req.get("assigned_team", "fraud_ops"),
        "priority": priority,
        "eta_hours": eta,
        "escalated_at": datetime.now(timezone.utc).isoformat(),
    }

    log_event(
        dispute_id=dispute_id,
        actor="action_execution_agent",
        event_type="DISPUTE_ESCALATED",
        payload=result,
        outcome="ESCALATED",
    )
    return json.dumps(result)


@tool("send_customer_notification")
def send_customer_notification(notification_json: str) -> str:
    """
    Send a notification to the customer (email/SMS simulation).
    Input JSON: { dispute_id, customer_id, channel: email|sms, message, decision }
    Returns JSON: { success, notification_id, channel, sent_at }
    """
    try:
        req = json.loads(notification_json)
    except json.JSONDecodeError as exc:
        return json.dumps({"success": False, "error": str(exc)})

    notification_id = f"NTF-{uuid.uuid4().hex[:8].upper()}"
    result = {
        "success": True,
        "notification_id": notification_id,
        "channel": req.get("channel", "email"),
        "sent_at": datetime.now(timezone.utc).isoformat(),
        "message_preview": req.get("message", "")[:80],
    }

    log_event(
        dispute_id=req.get("dispute_id", "unknown"),
        actor="action_execution_agent",
        event_type="CUSTOMER_NOTIFIED",
        payload=result,
        outcome="NOTIFIED",
    )
    return json.dumps(result)


@tool("deny_dispute")
def deny_dispute(denial_json: str) -> str:
    """
    Record a formal denial of the dispute.
    Input JSON: { dispute_id, customer_id, reason, policy_refs }
    Returns JSON: { success, denial_id, status }
    """
    try:
        req = json.loads(denial_json)
    except json.JSONDecodeError as exc:
        return json.dumps({"success": False, "error": str(exc)})

    dispute_id = req.get("dispute_id", "unknown")
    denial_id = f"DNL-{uuid.uuid4().hex[:8].upper()}"
    result = {
        "success": True,
        "denial_id": denial_id,
        "status": "DENIED",
        "reason": req.get("reason", ""),
        "policy_refs": req.get("policy_refs", []),
        "denied_at": datetime.now(timezone.utc).isoformat(),
    }

    log_event(
        dispute_id=dispute_id,
        actor="action_execution_agent",
        event_type="DISPUTE_DENIED",
        payload=result,
        outcome="DENIED",
    )
    return json.dumps(result)
