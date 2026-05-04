"""
Explainability layer: wraps agent outputs with structured reasoning chains.
Produces human-readable explanations and confidence scores for every decision.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field, asdict
from typing import Any

from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from governance.audit_trail import log_explanation

console = Console()


@dataclass
class ReasoningStep:
    step_name: str
    agent: str
    input_summary: str
    output_summary: str
    reasoning: str
    confidence: float          # 0.0–1.0
    evidence_refs: list[str] = field(default_factory=list)
    flags: list[str] = field(default_factory=list)   # e.g. ["high_amount", "repeat_customer"]


@dataclass
class DecisionExplanation:
    dispute_id: str
    final_decision: str        # APPROVE / DENY / ESCALATE / PARTIAL
    final_confidence: float
    risk_score: float
    steps: list[ReasoningStep] = field(default_factory=list)
    decision_rationale: str = ""
    policy_references: list[str] = field(default_factory=list)
    customer_facing_summary: str = ""

    # ── helpers ──────────────────────────────────────────────────────────────

    def add_step(self, step: ReasoningStep) -> str:
        """Append a step and persist it; returns explanation_id."""
        self.steps.append(step)
        return log_explanation(
            dispute_id=self.dispute_id,
            agent_name=step.agent,
            step=step.step_name,
            reasoning=step.reasoning,
            confidence=step.confidence,
            evidence_refs=step.evidence_refs,
        )

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    def render(self) -> None:
        """Pretty-print the full explanation to the console."""
        console.print(Panel(
            f"[bold cyan]Dispute:[/] {self.dispute_id}\n"
            f"[bold]Decision:[/] [{'green' if self.final_decision == 'APPROVE' else 'red'}]{self.final_decision}[/]\n"
            f"[bold]Confidence:[/] {self.final_confidence:.0%}   "
            f"[bold]Risk Score:[/] {self.risk_score:.2f}",
            title="[bold]Dispute Resolution — Explanation Report[/]",
            border_style="blue",
        ))

        table = Table(title="Reasoning Chain", show_lines=True)
        table.add_column("#", style="dim", width=3)
        table.add_column("Step", style="cyan")
        table.add_column("Agent")
        table.add_column("Reasoning", overflow="fold")
        table.add_column("Conf.", justify="right")
        table.add_column("Flags")

        for i, s in enumerate(self.steps, 1):
            table.add_row(
                str(i),
                s.step_name,
                s.agent,
                s.reasoning[:120] + ("…" if len(s.reasoning) > 120 else ""),
                f"{s.confidence:.0%}",
                ", ".join(s.flags) or "—",
            )
        console.print(table)

        if self.policy_references:
            console.print("[bold]Policy references:[/] " + ", ".join(self.policy_references))
        console.print(Panel(self.decision_rationale, title="Decision Rationale"))
        console.print(Panel(self.customer_facing_summary, title="Customer-Facing Summary"))

    def to_customer_report(self) -> str:
        """Minimal, jargon-free explanation for the customer."""
        return (
            f"Your dispute (ID: {self.dispute_id}) has been reviewed.\n"
            f"Decision: {self.final_decision}\n\n"
            f"{self.customer_facing_summary}"
        )
