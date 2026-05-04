# Agentic Dispute Resolution System

AI-powered customer dispute resolution built on **CrewAI**, with mandatory governance:
explainability, append-only audit trail, multi-agent orchestration, and optional human-in-the-loop.

## Architecture

```
                         ┌─────────────────────────────────┐
  Customer Dispute ──▶   │        CrewAI Sequential Crew    │
                         │                                  │
                         │  1. Intake Agent                 │
                         │     └─ classify, enrich data     │
                         │  2. Evidence Analyst Agent       │
                         │     └─ score evidence, flag fraud│
                         │  3. Policy Compliance Agent      │
                         │     └─ check rules, assign SLA   │
                         │  4. Decision Agent               │
                         │     └─ APPROVE/DENY/PARTIAL/ESC  │
                         │  5. ── HITL Gate (optional) ──   │
                         │  6. Action Execution Agent       │
                         │     └─ refund/deny/escalate/ntfy │
                         └─────────────────────────────────┘
                                        │
                         ┌──────────────▼──────────────────┐
                         │         Governance Layer         │
                         │  • Audit Trail (SQLite, append-  │
                         │    only, blocks DELETE/DROP)     │
                         │  • Explainability (reasoning     │
                         │    chain, confidence scores,     │
                         │    policy refs, customer report) │
                         └─────────────────────────────────┘
```

## Key Features

| Feature | Details |
|---|---|
| **Explainability** | Every agent logs its reasoning step, confidence score, evidence refs, and policy citations. Rendered as a structured report. |
| **Audit Trail** | Append-only SQLite DB (`data/audit.db`). Every event (intake, analysis, decision, action, HITL override) is immutably recorded. |
| **Orchestration** | CrewAI sequential process — 5 specialized agents with context passing between tasks. |
| **Human-in-the-Loop** | Triggered when `risk_score >= threshold` or decision is `ESCALATE`. Reviewer can override AI decision; override is audited. |
| **Policy Engine** | Rule-based policy checker with coded refs (POL-001 … POL-005). Swap for DB/rule-engine in production. |
| **Idempotent Actions** | Refunds/escalations use dispute_id as idempotency key — safe to retry. |
| **REST API** | FastAPI endpoints to submit disputes, query audit trail, and fetch reasoning chains. |

## Quick Start

```bash
cd dispute_resolution
cp .env.example .env
# Add your OPENAI_API_KEY to .env

pip install -r requirements.txt

# Run CLI demo (3 sample cases: duplicate charge, fraud, damaged goods)
python main.py

# Run with human-in-the-loop enabled
python main.py --hitl

# Run only the fraud case
python main.py --case 2

# Inspect audit trail for a past dispute
python main.py --report DSP-XXXXXXXX

# Start REST API
uvicorn api:app --reload --port 8000
```

## API Endpoints

| Method | Path | Description |
|---|---|---|
| `POST` | `/disputes/resolve` | Submit dispute for AI resolution |
| `GET` | `/disputes/{id}/audit` | Retrieve immutable audit trail |
| `GET` | `/disputes/{id}/explanations` | Retrieve agent reasoning chain |
| `GET` | `/disputes/{id}/report` | Full governance report |
| `GET` | `/health` | System health + HITL status |

## Decision Logic

```
amount ≤ $500 + category in [duplicate_charge, service_not_received]  → APPROVE
amount > $5000                                                          → ESCALATE (mandatory)
category in [fraud, identity_theft, chargeback_abuse]                  → ESCALATE
category in [partial_service_failure, damaged_goods]                   → PARTIAL
dispute_count > 3 in 90 days                                           → flag repeat_disputer
risk_score ≥ HITL_RISK_THRESHOLD (default 0.7)                         → trigger HITL
```

## Project Structure

```
dispute_resolution/
├── main.py              # CLI demo
├── api.py               # FastAPI REST API
├── crew.py              # DisputeResolutionCrew — orchestration
├── models.py            # Pydantic data models
├── agents/
│   └── definitions.py   # Agent factory functions
├── tools/
│   ├── policy_tools.py  # Policy checks, transaction/customer lookups
│   └── action_tools.py  # Refund, escalation, notification, denial
├── governance/
│   ├── audit_trail.py   # Append-only SQLite audit log
│   └── explainability.py # Reasoning chain + rich rendering
├── config/
│   ├── agents.yaml      # Agent config reference
│   └── tasks.yaml       # Task pipeline reference
└── data/
    └── audit.db         # Auto-created SQLite database
```

## Environment Variables

| Variable | Default | Description |
|---|---|---|
| `OPENAI_API_KEY` | — | Required |
| `MODEL` | `gpt-4o-mini` | LLM model to use |
| `HUMAN_IN_LOOP_ENABLED` | `false` | Enable HITL gate |
| `HITL_RISK_THRESHOLD` | `0.7` | Risk score above which HITL triggers |
