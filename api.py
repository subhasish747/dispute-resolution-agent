"""
FastAPI REST layer — submit disputes and query audit trails.
Run:  uvicorn api:app --reload --port 8000
"""
from __future__ import annotations

import os
import sys

# Ensure project root is on path when running via uvicorn
sys.path.insert(0, os.path.dirname(__file__))

from fastapi import FastAPI, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from crew import DisputeResolutionCrew
from governance.audit_trail import get_audit_trail, get_explanations
from models import DisputeInput, DisputeResult

app = FastAPI(
    title="Agentic Dispute Resolution API",
    description=(
        "AI-powered dispute resolution with explainability, audit trail, "
        "orchestration, and optional human-in-the-loop."
    ),
    version="1.0.0",
)

_crew: DisputeResolutionCrew | None = None


def _get_crew() -> DisputeResolutionCrew:
    global _crew
    if _crew is None:
        _crew = DisputeResolutionCrew()
    return _crew


@app.post("/disputes/resolve", response_model=DisputeResult, tags=["Disputes"])
async def resolve_dispute(dispute: DisputeInput) -> DisputeResult:
    """Submit a customer dispute for AI analysis and resolution."""
    try:
        result = _get_crew().resolve(dispute)
        return result
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@app.get("/disputes/{dispute_id}/audit", tags=["Governance"])
async def get_audit(dispute_id: str) -> JSONResponse:
    """Retrieve the full append-only audit trail for a dispute."""
    events = get_audit_trail(dispute_id)
    if not events:
        raise HTTPException(status_code=404, detail="No audit events found for dispute_id")
    return JSONResponse(content={"dispute_id": dispute_id, "events": events})


@app.get("/disputes/{dispute_id}/explanations", tags=["Governance"])
async def get_explanation(dispute_id: str) -> JSONResponse:
    """Retrieve the agent reasoning chain (explainability) for a dispute."""
    explanations = get_explanations(dispute_id)
    if not explanations:
        raise HTTPException(status_code=404, detail="No explanations found for dispute_id")
    return JSONResponse(content={"dispute_id": dispute_id, "reasoning_chain": explanations})


@app.get("/disputes/{dispute_id}/report", tags=["Governance"])
async def get_full_report(dispute_id: str) -> JSONResponse:
    """Full governance report: audit trail + reasoning chain."""
    report = _get_crew().get_audit_report(dispute_id)
    if not report["audit_trail"] and not report["explanations"]:
        raise HTTPException(status_code=404, detail="Dispute not found")
    return JSONResponse(content=report)


@app.get("/health", tags=["System"])
async def health() -> dict:
    return {"status": "ok", "hitl_enabled": os.getenv("HUMAN_IN_LOOP_ENABLED", "false")}
