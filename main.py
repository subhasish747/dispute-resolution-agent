"""
CLI demo — run example disputes without a web server.
Usage:
    cd dispute_resolution
    cp .env.example .env          # add your OPENAI_API_KEY
    python main.py                # runs 3 sample disputes
    python main.py --hitl         # enable human-in-the-loop interactively
    python main.py --report DSP-XXXX  # print audit report for a past dispute
"""
from __future__ import annotations

import argparse
import json
import os
import sys

from dotenv import load_dotenv
from rich.console import Console
from rich.table import Table

# ── bootstrap ────────────────────────────────────────────────────────────────
load_dotenv()
sys.path.insert(0, os.path.dirname(__file__))

from crew import DisputeResolutionCrew
from governance.audit_trail import get_audit_trail, get_explanations
from models import DisputeCategory, DisputeInput, Priority

console = Console()

SAMPLE_DISPUTES = [
    DisputeInput(
        customer_id="CUST-100",
        transaction_id="TXN-001",
        amount=120.00,
        category=DisputeCategory.DUPLICATE_CHARGE,
        description="I was charged twice for the same order on April 10.",
        evidence=["bank_statement_april.pdf", "order_confirmation.pdf"],
        priority=Priority.MEDIUM,
        customer_dispute_count=1,
        merchant_name="AcmeCorp",
        transaction_date="2026-04-10",
    ),
    DisputeInput(
        customer_id="CUST-200",
        transaction_id="TXN-002",
        amount=4800.00,
        category=DisputeCategory.FRAUD,
        description="I did not make this purchase. My card was stolen.",
        evidence=["police_report.pdf", "travel_records.pdf"],
        priority=Priority.CRITICAL,
        customer_dispute_count=5,
        merchant_name="GlobalShop",
        transaction_date="2026-04-25",
    ),
    DisputeInput(
        customer_id="CUST-300",
        transaction_id="TXN-004",
        amount=75.00,
        category=DisputeCategory.DAMAGED_GOODS,
        description="The item arrived severely damaged. I have photos.",
        evidence=["damage_photos.jpg", "return_request.pdf"],
        priority=Priority.LOW,
        customer_dispute_count=0,
        merchant_name="LocalMart",
        transaction_date="2026-05-01",
    ),
]


def print_audit_report(crew: DisputeResolutionCrew, dispute_id: str) -> None:
    report = crew.get_audit_report(dispute_id)
    if not report["audit_trail"]:
        console.print(f"[red]No data found for dispute {dispute_id}[/]")
        return

    console.rule(f"[bold]Audit Trail — {dispute_id}[/]")
    table = Table(show_lines=True)
    table.add_column("Timestamp", style="dim")
    table.add_column("Actor")
    table.add_column("Event")
    table.add_column("Outcome")
    table.add_column("Risk")
    for e in report["audit_trail"]:
        table.add_row(
            e["timestamp"][:19],
            e["actor"],
            e["event_type"],
            e["outcome"] or "—",
            f'{e["risk_score"]:.2f}' if e["risk_score"] else "—",
        )
    console.print(table)

    console.rule("[bold]Reasoning Chain[/]")
    for step in report["explanations"]:
        console.print(
            f"[cyan]{step['step']}[/] ({step['agent_name']}) "
            f"conf={step['confidence']:.0%}\n  {step['reasoning'][:200]}"
        )


def main() -> None:
    parser = argparse.ArgumentParser(description="Dispute Resolution CLI Demo")
    parser.add_argument("--hitl", action="store_true",
                        help="Enable human-in-the-loop for this run")
    parser.add_argument("--report", metavar="DISPUTE_ID",
                        help="Print audit report for a past dispute")
    parser.add_argument("--case", type=int, choices=[1, 2, 3],
                        help="Run only one sample case (1=duplicate, 2=fraud, 3=damaged)")
    args = parser.parse_args()

    if args.hitl:
        os.environ["HUMAN_IN_LOOP_ENABLED"] = "true"

    crew = DisputeResolutionCrew()

    if args.report:
        print_audit_report(crew, args.report)
        return

    cases = (
        [SAMPLE_DISPUTES[args.case - 1]] if args.case
        else SAMPLE_DISPUTES
    )

    results = []
    for i, dispute in enumerate(cases, 1):
        console.rule(f"[bold blue]Case {i}/{len(cases)}: {dispute.category.value} — ${dispute.amount}[/]")
        result = crew.resolve(dispute)
        results.append(result)

        console.print(
            f"\n[bold]Result:[/] decision=[bold {'green' if result.decision.value == 'APPROVE' else 'red'}]"
            f"{result.decision.value}[/]  confidence={result.confidence:.0%}  "
            f"risk={result.risk_score:.2f}  human_reviewed={result.human_reviewed}"
        )
        if result.refund_amount:
            console.print(f"  Refund: ${result.refund_amount:.2f}")
        console.print(f"  Customer: {result.customer_message[:100]}")
        if result.action_ids:
            console.print(f"  Action IDs: {', '.join(result.action_ids)}")

        console.print()

    # Summary table
    console.rule("[bold]Run Summary[/]")
    summary = Table(show_lines=True)
    summary.add_column("Dispute ID")
    summary.add_column("Decision")
    summary.add_column("Confidence", justify="right")
    summary.add_column("Risk", justify="right")
    summary.add_column("Refund", justify="right")
    summary.add_column("HITL")
    for r in results:
        summary.add_row(
            r.dispute_id,
            r.decision.value,
            f"{r.confidence:.0%}",
            f"{r.risk_score:.2f}",
            f"${r.refund_amount:.2f}" if r.refund_amount else "—",
            "Yes" if r.human_reviewed else "No",
        )
    console.print(summary)
    console.print(
        "\n[dim]Audit trail stored in data/audit.db — "
        "rerun with --report <DISPUTE_ID> to inspect.[/]"
    )


if __name__ == "__main__":
    main()
