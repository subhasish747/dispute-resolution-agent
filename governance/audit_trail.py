"""
Append-only audit trail stored in SQLite via SQLAlchemy.
Every agent action, LLM call, decision, and human override is recorded.
"""
import json
import uuid
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import (
    Column, DateTime, Integer, String, Text, Float, create_engine, event
)
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

_ENGINE = create_engine("sqlite:///data/audit.db", echo=False)


class _Base(DeclarativeBase):
    pass


class AuditEvent(_Base):
    __tablename__ = "audit_events"

    id = Column(Integer, primary_key=True, autoincrement=True)
    event_id = Column(String(36), nullable=False, default=lambda: str(uuid.uuid4()))
    dispute_id = Column(String(36), nullable=False, index=True)
    timestamp = Column(DateTime(timezone=True), nullable=False,
                       default=lambda: datetime.now(timezone.utc))
    actor = Column(String(128), nullable=False)   # agent name or "human"
    event_type = Column(String(64), nullable=False)
    payload = Column(Text, nullable=False)         # JSON blob
    risk_score = Column(Float, nullable=True)
    outcome = Column(String(64), nullable=True)
    reasoning_ref = Column(String(36), nullable=True)  # FK to ExplanationEntry


class ExplanationEntry(_Base):
    __tablename__ = "explanations"

    id = Column(Integer, primary_key=True, autoincrement=True)
    explanation_id = Column(String(36), nullable=False, default=lambda: str(uuid.uuid4()))
    dispute_id = Column(String(36), nullable=False, index=True)
    agent_name = Column(String(128), nullable=False)
    step = Column(String(128), nullable=False)
    reasoning = Column(Text, nullable=False)
    confidence = Column(Float, nullable=True)
    evidence_refs = Column(Text, nullable=True)  # JSON list
    created_at = Column(DateTime(timezone=True), nullable=False,
                        default=lambda: datetime.now(timezone.utc))


# Prevent DELETE / DROP on audit tables
@event.listens_for(_ENGINE, "before_execute")
def _block_destructive(conn, clauseelement, multiparams, params, execution_options):
    sql = str(clauseelement).strip().upper()
    if sql.startswith(("DELETE", "DROP", "TRUNCATE")):
        raise PermissionError("Audit trail is append-only — destructive SQL blocked.")


_Base.metadata.create_all(_ENGINE)
_Session = sessionmaker(bind=_ENGINE)


# ── public API ──────────────────────────────────────────────────────────────

def log_event(
    dispute_id: str,
    actor: str,
    event_type: str,
    payload: dict[str, Any],
    *,
    risk_score: float | None = None,
    outcome: str | None = None,
    reasoning_ref: str | None = None,
) -> str:
    """Append an event to the audit trail; returns the event_id."""
    with _Session() as session:
        entry = AuditEvent(
            dispute_id=dispute_id,
            actor=actor,
            event_type=event_type,
            payload=json.dumps(payload, default=str),
            risk_score=risk_score,
            outcome=outcome,
            reasoning_ref=reasoning_ref,
        )
        session.add(entry)
        session.commit()
        return entry.event_id


def log_explanation(
    dispute_id: str,
    agent_name: str,
    step: str,
    reasoning: str,
    *,
    confidence: float | None = None,
    evidence_refs: list[str] | None = None,
) -> str:
    """Persist an explanation step; returns explanation_id."""
    with _Session() as session:
        entry = ExplanationEntry(
            dispute_id=dispute_id,
            agent_name=agent_name,
            step=step,
            reasoning=reasoning,
            confidence=confidence,
            evidence_refs=json.dumps(evidence_refs or []),
        )
        session.add(entry)
        session.commit()
        return entry.explanation_id


def get_audit_trail(dispute_id: str) -> list[dict]:
    with _Session() as session:
        rows = (
            session.query(AuditEvent)
            .filter(AuditEvent.dispute_id == dispute_id)
            .order_by(AuditEvent.timestamp)
            .all()
        )
        return [
            {
                "event_id": r.event_id,
                "timestamp": r.timestamp.isoformat(),
                "actor": r.actor,
                "event_type": r.event_type,
                "payload": json.loads(r.payload),
                "risk_score": r.risk_score,
                "outcome": r.outcome,
                "reasoning_ref": r.reasoning_ref,
            }
            for r in rows
        ]


def get_explanations(dispute_id: str) -> list[dict]:
    with _Session() as session:
        rows = (
            session.query(ExplanationEntry)
            .filter(ExplanationEntry.dispute_id == dispute_id)
            .order_by(ExplanationEntry.created_at)
            .all()
        )
        return [
            {
                "explanation_id": r.explanation_id,
                "agent_name": r.agent_name,
                "step": r.step,
                "reasoning": r.reasoning,
                "confidence": r.confidence,
                "evidence_refs": json.loads(r.evidence_refs or "[]"),
                "created_at": r.created_at.isoformat(),
            }
            for r in rows
        ]
