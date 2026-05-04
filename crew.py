"""
DisputeResolutionCrew — orchestrates all agents in a sequential pipeline.

Flow:
  intake → evidence → policy → decision → [HITL gate] → action

Human-in-the-loop (HITL) is triggered when:
  - HUMAN_IN_LOOP_ENABLED=true AND
  - computed risk_score >= HITL_RISK_THRESHOLD OR decision is ESCALATE
"""
from __future__ import annotations

import json
import os
import re
from typing import Any

from crewai import Crew, Process, Task
from langchain_openai import ChatOpenAI
from rich.console import Console
from rich.panel import Panel
from rich.prompt import Confirm, Prompt

from agents.definitions import (
    make_action_agent,
    make_decision_agent,
    make_evidence_agent,
    make_intake_agent,
    make_policy_agent,
)
from governance.audit_trail import log_event, get_audit_trail, get_explanations
from governance.explainability import DecisionExplanation, ReasoningStep
from models import DisputeInput, DisputeResult, DecisionType

console = Console()


def _make_llm() -> ChatOpenAI:
    return ChatOpenAI(
        model=os.getenv("MODEL", "gpt-4o-mini"),
        temperature=0.1,
    )


def _extract_json_block(text: str) -> dict[str, Any]:
    """Pull first JSON object out of agent output text."""
    match = re.search(r"\{[\s\S]*\}", text)
    if match:
        try:
            return json.loads(match.group())
        except json.JSONDecodeError:
            pass
    return {}


class DisputeResolutionCrew:
    def __init__(self):
        self.llm = _make_llm()
        self.hitl_enabled = os.getenv("HUMAN_IN_LOOP_ENABLED", "false").lower() == "true"
        self.hitl_threshold = float(os.getenv("HITL_RISK_THRESHOLD", "0.7"))

        self._intake = make_intake_agent(self.llm)
        self._evidence = make_evidence_agent(self.llm)
        self._policy = make_policy_agent(self.llm)
        self._decision = make_decision_agent(self.llm)
        self._action = make_action_agent(self.llm)

    # ── public entry point ───────────────────────────────────────────────────

    def resolve(self, dispute: DisputeInput) -> DisputeResult:
        explanation = DecisionExplanation(
            dispute_id=dispute.dispute_id,
            final_decision="PENDING",
            final_confidence=0.0,
            risk_score=0.0,
        )

        log_event(
            dispute_id=dispute.dispute_id,
            actor="system",
            event_type="DISPUTE_RECEIVED",
            payload=dispute.model_dump(mode="json"),
        )

        dispute_ctx = dispute.model_dump_json()

        # ── Task 1: Intake ───────────────────────────────────────────────────
        t_intake = Task(
            description=(
                f"Intake and classify this dispute. Dispute data:\n{dispute_ctx}\n\n"
                "Use lookup_transaction and get_customer_history tools to enrich the data. "
                "Output a JSON object with keys: dispute_id, category, priority, "
                "customer_risk_flags, evidence_count, intake_notes, reasoning."
            ),
            expected_output=(
                "JSON with: dispute_id, category, priority, customer_risk_flags (list), "
                "evidence_count, intake_notes, reasoning."
            ),
            agent=self._intake,
        )

        # ── Task 2: Evidence Analysis ────────────────────────────────────────
        t_evidence = Task(
            description=(
                "Analyze the evidence for this dispute using the intake summary above. "
                "Original dispute: " + dispute_ctx + "\n"
                "Output JSON: evidence_quality_score (0-1), supporting_evidence (list), "
                "contradicting_evidence (list), missing_evidence (list), "
                "fraud_indicators (list), reasoning."
            ),
            expected_output=(
                "JSON with: evidence_quality_score, supporting_evidence, "
                "contradicting_evidence, missing_evidence, fraud_indicators, reasoning."
            ),
            agent=self._evidence,
            context=[t_intake],
        )

        # ── Task 3: Policy Check ─────────────────────────────────────────────
        t_policy = Task(
            description=(
                "Check the dispute against all policies. "
                "Use check_policy tool with: "
                + json.dumps({
                    "dispute_id": dispute.dispute_id,
                    "category": dispute.category.value,
                    "amount": dispute.amount,
                    "customer_dispute_count": dispute.customer_dispute_count,
                    "priority": dispute.priority.value,
                })
                + "\nAlso use get_customer_history for customer_id: " + dispute.customer_id + "\n"
                "Output JSON: policy_flags, recommendation, sla_hours, policy_refs, "
                "compliance_notes, risk_score (0-1), reasoning."
            ),
            expected_output=(
                "JSON with: policy_flags, recommendation, sla_hours, policy_refs, "
                "compliance_notes, risk_score, reasoning."
            ),
            agent=self._policy,
            context=[t_intake, t_evidence],
        )

        # ── Task 4: Decision ─────────────────────────────────────────────────
        t_decision = Task(
            description=(
                "Make the final resolution decision based on all prior analysis. "
                "Decision must be one of: APPROVE, DENY, PARTIAL, ESCALATE. "
                "Output JSON: decision, confidence (0-1), risk_score (0-1), "
                "refund_amount (if applicable), decision_rationale, "
                "customer_facing_summary, policy_refs, flags."
            ),
            expected_output=(
                "JSON with: decision, confidence, risk_score, refund_amount, "
                "decision_rationale, customer_facing_summary, policy_refs, flags."
            ),
            agent=self._decision,
            context=[t_intake, t_evidence, t_policy],
        )

        # ── Run phases 1–4 ───────────────────────────────────────────────────
        analysis_crew = Crew(
            agents=[self._intake, self._evidence, self._policy, self._decision],
            tasks=[t_intake, t_evidence, t_policy, t_decision],
            process=Process.sequential,
            verbose=True,
        )
        analysis_result = analysis_crew.kickoff()

        # Parse decision from last task output
        raw_output = str(analysis_result)
        decision_data = _extract_json_block(raw_output)

        # Record explanation steps
        for task, step_name, agent_name in [
            (t_intake, "intake_classification", "Dispute Intake Specialist"),
            (t_evidence, "evidence_analysis", "Evidence Analyst"),
            (t_policy, "policy_compliance", "Policy Compliance Officer"),
            (t_decision, "final_decision", "Dispute Resolution Decision Maker"),
        ]:
            task_out = str(task.output) if hasattr(task, "output") else ""
            parsed = _extract_json_block(task_out) or {}
            explanation.add_step(ReasoningStep(
                step_name=step_name,
                agent=agent_name,
                input_summary=f"Dispute {dispute.dispute_id}",
                output_summary=task_out[:200],
                reasoning=parsed.get("reasoning", task_out[:300]),
                confidence=float(parsed.get("confidence", parsed.get("evidence_quality_score", 0.5))),
                evidence_refs=parsed.get("supporting_evidence", []),
                flags=parsed.get("policy_flags", parsed.get("fraud_indicators", [])),
            ))

        decision_str = decision_data.get("decision", "ESCALATE").upper()
        confidence = float(decision_data.get("confidence", 0.5))
        risk_score = float(decision_data.get("risk_score", 0.5))
        refund_amount = decision_data.get("refund_amount")
        rationale = decision_data.get("decision_rationale", raw_output[:300])
        customer_summary = decision_data.get("customer_facing_summary", "Your dispute is under review.")
        policy_refs = decision_data.get("policy_refs", [])

        explanation.final_decision = decision_str
        explanation.final_confidence = confidence
        explanation.risk_score = risk_score
        explanation.decision_rationale = rationale
        explanation.customer_facing_summary = customer_summary
        explanation.policy_references = policy_refs

        log_event(
            dispute_id=dispute.dispute_id,
            actor="decision_agent",
            event_type="DECISION_MADE",
            payload=decision_data,
            risk_score=risk_score,
            outcome=decision_str,
        )

        # ── HITL Gate ────────────────────────────────────────────────────────
        human_reviewed = False
        human_reviewer = None
        human_notes = None

        if self._should_trigger_hitl(decision_str, risk_score):
            decision_str, confidence, human_reviewer, human_notes = self._human_review_gate(
                dispute, decision_str, confidence, risk_score, explanation
            )
            human_reviewed = True

        # ── Task 5: Action Execution ─────────────────────────────────────────
        action_task_desc = self._build_action_task(
            dispute, decision_str, confidence, refund_amount, customer_summary, policy_refs
        )
        t_action = Task(
            description=action_task_desc,
            expected_output=(
                "JSON with: actions_taken (list of {action, id, status}), "
                "notification_sent (bool), summary."
            ),
            agent=self._action,
        )
        action_crew = Crew(
            agents=[self._action],
            tasks=[t_action],
            process=Process.sequential,
            verbose=True,
        )
        action_result = action_crew.kickoff()
        action_data = _extract_json_block(str(action_result)) or {}
        action_ids = [
            a.get("id", "") for a in action_data.get("actions_taken", [])
            if a.get("id")
        ]

        log_event(
            dispute_id=dispute.dispute_id,
            actor="action_execution_agent",
            event_type="ACTIONS_COMPLETED",
            payload=action_data,
            outcome=decision_str,
        )

        # ── Render explanation ───────────────────────────────────────────────
        explanation.render()

        return DisputeResult(
            dispute_id=dispute.dispute_id,
            decision=DecisionType(decision_str),
            confidence=confidence,
            risk_score=risk_score,
            refund_amount=float(refund_amount) if refund_amount else None,
            action_ids=action_ids,
            explanation_summary=rationale,
            customer_message=customer_summary,
            policy_refs=policy_refs,
            human_reviewed=human_reviewed,
            human_reviewer=human_reviewer,
            human_notes=human_notes,
        )

    # ── helpers ──────────────────────────────────────────────────────────────

    def _should_trigger_hitl(self, decision: str, risk_score: float) -> bool:
        if not self.hitl_enabled:
            return False
        return risk_score >= self.hitl_threshold or decision == "ESCALATE"

    def _human_review_gate(
        self,
        dispute: DisputeInput,
        ai_decision: str,
        ai_confidence: float,
        risk_score: float,
        explanation: DecisionExplanation,
    ) -> tuple[str, float, str, str]:
        console.print(Panel(
            f"[bold yellow]HUMAN REVIEW REQUIRED[/]\n\n"
            f"Dispute ID : {dispute.dispute_id}\n"
            f"AI Decision: [bold]{ai_decision}[/]  Confidence: {ai_confidence:.0%}\n"
            f"Risk Score : {risk_score:.2f}\n"
            f"Amount     : ${dispute.amount:.2f}  Category: {dispute.category.value}\n\n"
            f"[italic]{explanation.decision_rationale[:400]}[/]",
            title="[bold red]Human-in-the-Loop Gate[/]",
            border_style="yellow",
        ))

        override = Confirm.ask(
            f"AI recommends [bold]{ai_decision}[/]. Override?", default=False
        )
        reviewer = Prompt.ask("Reviewer ID / Name")
        notes = Prompt.ask("Review notes")

        final_decision = ai_decision
        final_confidence = ai_confidence

        if override:
            options = ["APPROVE", "DENY", "PARTIAL", "ESCALATE"]
            final_decision = Prompt.ask(
                "Enter new decision", choices=options, default=ai_decision
            )
            final_confidence = 1.0  # human override is certain

        log_event(
            dispute_id=dispute.dispute_id,
            actor=reviewer,
            event_type="HUMAN_REVIEW",
            payload={
                "ai_decision": ai_decision,
                "final_decision": final_decision,
                "override": override,
                "notes": notes,
            },
            outcome=final_decision,
        )

        return final_decision, final_confidence, reviewer, notes

    def _build_action_task(
        self,
        dispute: DisputeInput,
        decision: str,
        confidence: float,
        refund_amount: Any,
        customer_summary: str,
        policy_refs: list[str],
    ) -> str:
        amount = refund_amount if refund_amount else dispute.amount
        base = (
            f"Execute the resolution for dispute {dispute.dispute_id}.\n"
            f"Decision: {decision}  Confidence: {confidence:.0%}\n"
            f"Customer ID: {dispute.customer_id}  Amount: ${dispute.amount:.2f}\n\n"
        )
        if decision == "APPROVE":
            return base + (
                f"1. Call execute_refund with: "
                + json.dumps({"dispute_id": dispute.dispute_id, "customer_id": dispute.customer_id,
                               "amount": float(dispute.amount), "refund_type": "full",
                               "reason": "Dispute approved"})
                + f"\n2. Call send_customer_notification with channel=email, message='{customer_summary}', "
                + f"decision=APPROVED."
                + "\n3. Output JSON with actions_taken list, notification_sent=true, summary."
            )
        elif decision == "PARTIAL":
            return base + (
                f"1. Call execute_refund with: "
                + json.dumps({"dispute_id": dispute.dispute_id, "customer_id": dispute.customer_id,
                               "amount": float(amount), "refund_type": "partial",
                               "reason": "Partial dispute resolution"})
                + f"\n2. Call send_customer_notification with channel=email, "
                + f"message='{customer_summary}', decision=PARTIAL."
                + "\n3. Output JSON with actions_taken list, notification_sent=true, summary."
            )
        elif decision == "DENY":
            return base + (
                f"1. Call deny_dispute with: "
                + json.dumps({"dispute_id": dispute.dispute_id, "customer_id": dispute.customer_id,
                               "reason": "Dispute denied per policy", "policy_refs": policy_refs})
                + f"\n2. Call send_customer_notification with channel=email, "
                + f"message='{customer_summary}', decision=DENIED."
                + "\n3. Output JSON with actions_taken list, notification_sent=true, summary."
            )
        else:  # ESCALATE
            return base + (
                f"1. Call escalate_dispute with: "
                + json.dumps({"dispute_id": dispute.dispute_id, "reason": "Requires human review",
                               "priority": dispute.priority.value, "assigned_team": "fraud_ops"})
                + f"\n2. Call send_customer_notification with channel=email, "
                + f"message='{customer_summary}', decision=ESCALATED."
                + "\n3. Output JSON with actions_taken list, notification_sent=true, summary."
            )

    # ── reporting ────────────────────────────────────────────────────────────

    def get_audit_report(self, dispute_id: str) -> dict:
        return {
            "dispute_id": dispute_id,
            "audit_trail": get_audit_trail(dispute_id),
            "explanations": get_explanations(dispute_id),
        }
