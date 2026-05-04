# Agentic Dispute Resolution System — Demo Guide

## Overview

This guide walks through a live demonstration of the system end-to-end.
Three pre-built cases cover the full decision spectrum: auto-approval, fraud escalation,
and partial refund with optional human review.

---

## Prerequisites

```bash
cd /Users/subhasishnag/Documents/Work/2026/dispute_resolution

# 1. Copy and fill in the env file
cp .env.example .env
# Open .env and set:
#   OPENAI_API_KEY=sk-...
#   MODEL=gpt-4o-mini          (or gpt-4o for better reasoning quality)
#   HUMAN_IN_LOOP_ENABLED=false
#   HITL_RISK_THRESHOLD=0.7

# 2. Install dependencies
pip install -r requirements.txt

# 3. Verify the setup
python -c "from crew import DisputeResolutionCrew; print('Setup OK')"
```

---

## System Architecture (Talking Points)

```
Customer Dispute Input
        │
        ▼
┌───────────────────────────────────────────────────────────┐
│                   CrewAI Sequential Crew                  │
│                                                           │
│  ① Intake Agent          classify + enrich               │
│         │                                                 │
│  ② Evidence Analyst      score evidence, flag fraud      │
│         │                                                 │
│  ③ Policy Officer        check rules, assign SLA         │
│         │                                                 │
│  ④ Decision Agent        APPROVE / DENY / PARTIAL / ESC  │
│         │                                                 │
│  ⑤ ── HITL Gate ──       human override (optional)       │
│         │                                                 │
│  ⑥ Action Agent          refund / deny / escalate / ntfy │
└───────────────────────────────────────────────────────────┘
        │                           │
        ▼                           ▼
  Audit Trail (SQLite)     Explainability Report
  append-only, tamper-     reasoning chain,
  resistant                confidence scores,
                           policy citations
```

**Key design decisions to highlight:**
- Each agent has a single responsibility and a scoped toolset — no agent can call another agent's tools
- Tasks are chained with `context=[...]` so each agent sees prior findings without re-running them
- The governance layer is outside CrewAI — it cannot be bypassed by any agent
- The HITL gate sits between decision and action — the AI never acts on a high-risk case without human sign-off

---

## Demo Case 1 — Auto-Approval (Duplicate Charge)

**Scenario:** Customer was charged twice for the same order. Amount: $120. Clean history.

**What to expect:** Policy POL-001 triggers auto-approval. Refund issued, customer notified.
No HITL required (risk score will be low).

```bash
python main.py --case 1
```

**Walk through the output:**

1. **Intake Agent** — fetches transaction TXN-001, confirms duplicate charge, assigns MEDIUM priority
2. **Evidence Analyst** — scores evidence ~0.85, no fraud indicators
3. **Policy Officer** — fires POL-001 (low-value auto-approval), SLA = 48h
4. **Decision Agent** — outputs `APPROVE`, confidence ~90%, risk ~0.2
5. **Action Agent** — calls `execute_refund` → prints `REF-XXXXXXXX PROCESSED`, then `send_customer_notification`
6. **Explanation Report** — rich table showing reasoning chain, confidence per step, policy refs
7. **Run Summary** — tabular view of all cases run

**Points to highlight:**
- The refund tool is idempotent — running twice won't double-refund (dispute_id is the idempotency key)
- Every action writes to the audit trail automatically, not by agent instruction

---

## Demo Case 2 — Fraud Escalation with Human-in-the-Loop

**Scenario:** Customer reports card stolen. Amount: $4,800. Repeat disputer (5 disputes in 90 days).

**What to expect:** High amount + fraud category triggers mandatory escalation (POL-002, POL-003).
Risk score will exceed 0.7 → HITL gate fires.

```bash
# Enable HITL for this demo
python main.py --case 2 --hitl
```

**Walk through the output:**

1. **Intake Agent** — fetches TXN-002, customer history shows 5 prior disputes → `repeat_disputer` flag
2. **Evidence Analyst** — police report noted, but 5 dispute history raises contradicting evidence score
3. **Policy Officer** — fires POL-002 (high-value escalation) + POL-003 (high-risk category) + POL-005 (repeat disputer)
4. **Decision Agent** — outputs `ESCALATE`, risk ~0.85

**HITL Gate fires here — interactive console prompt:**

```
╭──────────────── Human-in-the-Loop Gate ─────────────────╮
│ HUMAN REVIEW REQUIRED                                    │
│                                                          │
│ Dispute ID : DSP-XXXXXXXX                                │
│ AI Decision: ESCALATE   Confidence: 82%                  │
│ Risk Score : 0.85                                        │
│ Amount     : $4800.00   Category: fraud                  │
│                                                          │
│ (AI rationale shown here...)                             │
╰──────────────────────────────────────────────────────────╯
AI recommends ESCALATE. Override? [y/N]:
```

**Demo options at this point:**

- **Option A — Accept AI decision:** Press Enter (No). The escalation ticket is created and audited.
- **Option B — Override to APPROVE:** Type `y`, enter reviewer name `demo-reviewer`, enter notes,
  select `APPROVE`. The override is recorded in the audit trail with your reviewer ID.

5. **Action Agent** — calls `escalate_dispute` → prints `ESC-XXXXXXXX fraud_ops ETA: 4h`
6. **Points to highlight:**
   - Human override is a first-class audit event — who, when, what changed, and why
   - The AI never executes a high-risk action autonomously when HITL is enabled
   - After override the system continues automatically — no manual hand-off needed

---

## Demo Case 3 — Partial Refund (Damaged Goods)

**Scenario:** Item arrived damaged. Amount: $75. First-time disputer, good account standing.

**What to expect:** POL-004 (partial refund eligible). Decision: `PARTIAL`.

```bash
python main.py --case 3
```

**Walk through the output:**

1. **Intake Agent** — TXN-004 lookup, no prior disputes for CUST-300
2. **Evidence Analyst** — damage photos cited as supporting evidence
3. **Policy Officer** — POL-004 fires, partial refund recommended
4. **Decision Agent** — `PARTIAL`, confidence ~80%, risk ~0.3
5. **Action Agent** — calls `execute_refund` with `refund_type=partial`

---

## Demo Case 4 — Run All Three Cases Together

```bash
python main.py
```

After all cases complete, a **Run Summary table** is printed showing:

| Dispute ID | Decision | Confidence | Risk | Refund | HITL |
|---|---|---|---|---|---|
| DSP-... | APPROVE | 91% | 0.18 | $120.00 | No |
| DSP-... | ESCALATE | 83% | 0.87 | — | Yes |
| DSP-... | PARTIAL | 78% | 0.31 | $75.00 | No |

---

## Demo: Audit Trail Query

After running any case, copy a dispute ID from the output and inspect its full trail:

```bash
python main.py --report DSP-XXXXXXXX
```

**Output includes:**

- **Audit Trail table** — every event in chronological order: DISPUTE_RECEIVED → DECISION_MADE →
  REFUND_EXECUTED → CUSTOMER_NOTIFIED (plus HUMAN_REVIEW if HITL was triggered)
- **Reasoning Chain** — each agent's step with confidence score and first 200 chars of reasoning

**Points to highlight:**
- The DB blocks all DELETE / DROP at the SQLAlchemy engine level — no agent or code path can erase history
- Each event carries actor, timestamp (UTC), event_type, risk_score, and outcome
- Human overrides appear as their own events with reviewer ID

---

## Demo: REST API

In a second terminal:

```bash
uvicorn api:app --reload --port 8000
```

**Swagger UI:** open `http://localhost:8000/docs`

### Submit a dispute via API

```bash
curl -s -X POST http://localhost:8000/disputes/resolve \
  -H "Content-Type: application/json" \
  -d '{
    "customer_id": "CUST-100",
    "transaction_id": "TXN-003",
    "amount": 350.00,
    "category": "service_not_received",
    "description": "I never received my order.",
    "evidence": ["tracking_screenshot.png"],
    "priority": "medium",
    "customer_dispute_count": 0
  }' | python3 -m json.tool
```

### Query the audit trail

```bash
# Replace DSP-XXXXXXXX with the dispute_id from the response above
curl -s http://localhost:8000/disputes/DSP-XXXXXXXX/audit | python3 -m json.tool
```

### Query the reasoning chain

```bash
curl -s http://localhost:8000/disputes/DSP-XXXXXXXX/explanations | python3 -m json.tool
```

### Full governance report

```bash
curl -s http://localhost:8000/disputes/DSP-XXXXXXXX/report | python3 -m json.tool
```

---

## What Each Governance Component Shows

### Explainability
- **Who decided what and why** — each agent's reasoning is persisted, not just the final answer
- **Confidence scores per step** — shows where the AI is uncertain (e.g. evidence analyst at 55% vs decision agent at 90%)
- **Policy references** — every rule citation is traceable to a specific policy code
- **Customer-facing summary** — plain-language explanation auto-generated for the customer

### Audit Trail
- **Complete chain of custody** — from dispute received to action confirmed
- **Tamper-resistance** — append-only enforced at DB engine level, not application level
- **Human override visibility** — reviewer identity, timestamp, original AI decision, and new decision all recorded
- **Risk score timeline** — shows how risk changed as each agent contributed findings

### Orchestration
- **Sequential pipeline with context propagation** — later agents see earlier agents' outputs
- **Independent toolsets** — each agent can only call tools appropriate to its role
- **Separation of analysis and action** — decisions and executions are separate crews; analysis cannot accidentally trigger actions

---

## Key Questions & Answers for Stakeholders

**Q: What prevents an agent from making up a policy?**
The policy agent calls the `check_policy` tool, which runs deterministic rule code — it does not ask the LLM to invent policy. Policy codes (POL-001…005) are hard-coded in `tools/policy_tools.py`.

**Q: Can the audit trail be tampered with?**
No. A SQLAlchemy `before_execute` event listener raises `PermissionError` on any `DELETE`, `DROP`, or `TRUNCATE` statement, regardless of which code path triggers it.

**Q: What happens if the LLM returns malformed JSON?**
`_extract_json_block()` in `crew.py` extracts the first valid JSON object from the response. If none is found, it defaults to `ESCALATE` (the safest option) rather than crashing.

**Q: How is HITL triggered?**
Two conditions (either is sufficient): `risk_score >= HITL_RISK_THRESHOLD` (configurable, default 0.7) OR the AI decision is `ESCALATE`. Both are evaluated after the decision agent completes, before any action is taken.

**Q: Is the refund idempotent?**
Yes. `execute_refund` uses `f"refund:{dispute_id}"` as an in-memory idempotency key. In production this would be a database unique constraint on the dispute_id + action_type pair.

**Q: How do I plug in a real payment processor?**
Replace the simulated logic in `tools/action_tools.py::execute_refund` with your payment API call. The audit logging, idempotency key, and CrewAI tool interface stay unchanged.

---

## Extending the System

| Extension | Where to change |
|---|---|
| Add a new policy rule | `tools/policy_tools.py` — add to `_POLICIES` dict and the check logic |
| Add a new agent (e.g. Fraud Scoring) | `agents/definitions.py` — new factory function; wire into `crew.py` |
| Replace SQLite with Postgres | `governance/audit_trail.py` — change `create_engine(...)` connection string |
| Add email delivery to notifications | `tools/action_tools.py::send_customer_notification` — add SMTP/SES call |
| Add a second HITL tier (manager approval) | `crew.py::_human_review_gate` — add a second interactive prompt for decisions above a higher threshold |
| Export audit trail to SIEM | `governance/audit_trail.py` — add a post-insert hook that forwards to Splunk/Datadog |
