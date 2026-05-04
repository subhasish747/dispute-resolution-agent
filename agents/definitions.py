"""
CrewAI agent factory functions.
Each agent is single-responsibility and has a focused toolset.
"""
from crewai import Agent

from tools.policy_tools import check_policy, lookup_transaction, get_customer_history
from tools.action_tools import execute_refund, escalate_dispute, send_customer_notification, deny_dispute


def make_intake_agent(llm) -> Agent:
    return Agent(
        role="Dispute Intake Specialist",
        goal=(
            "Receive, validate, and classify the incoming dispute. "
            "Extract all structured fields, identify any missing information, "
            "and assign a priority level. Produce a clean, structured dispute summary."
        ),
        backstory=(
            "You are a meticulous intake officer with expertise in financial disputes. "
            "You ensure every dispute is correctly classified before deeper investigation begins. "
            "You always explain your classification rationale."
        ),
        tools=[lookup_transaction, get_customer_history],
        llm=llm,
        verbose=True,
        allow_delegation=False,
    )


def make_evidence_agent(llm) -> Agent:
    return Agent(
        role="Evidence Analyst",
        goal=(
            "Thoroughly analyze all evidence submitted with the dispute. "
            "Cross-reference transaction records, identify inconsistencies, "
            "and compute an evidence quality score (0–1). "
            "Document every finding with the source and your reasoning."
        ),
        backstory=(
            "You are a forensic analyst specializing in financial transaction evidence. "
            "You are objective, methodical, and never jump to conclusions without evidence. "
            "You flag both supporting and contradicting evidence."
        ),
        tools=[lookup_transaction, get_customer_history],
        llm=llm,
        verbose=True,
        allow_delegation=False,
    )


def make_policy_agent(llm) -> Agent:
    return Agent(
        role="Policy Compliance Officer",
        goal=(
            "Evaluate the dispute against all applicable company policies. "
            "Identify policy violations, eligible refund amounts, SLA requirements, "
            "and any mandatory escalation triggers. "
            "Reference specific policy codes in your output."
        ),
        backstory=(
            "You are an expert in consumer financial protection regulations and internal "
            "company dispute policies. You ensure every decision is defensible, compliant, "
            "and consistent with precedent. You cite policy numbers explicitly."
        ),
        tools=[check_policy, get_customer_history],
        llm=llm,
        verbose=True,
        allow_delegation=False,
    )


def make_decision_agent(llm) -> Agent:
    return Agent(
        role="Dispute Resolution Decision Maker",
        goal=(
            "Synthesize findings from intake, evidence, and policy agents to make a "
            "final, well-reasoned decision: APPROVE, DENY, PARTIAL, or ESCALATE. "
            "Assign a confidence score and risk score. "
            "Produce a complete rationale and a customer-facing explanation."
        ),
        backstory=(
            "You are a senior dispute resolution expert trusted to make fair, consistent, "
            "and explainable decisions. You weigh all inputs, consider edge cases, "
            "and always document the 'why' behind every decision for audit purposes."
        ),
        tools=[check_policy],
        llm=llm,
        verbose=True,
        allow_delegation=False,
    )


def make_action_agent(llm) -> Agent:
    return Agent(
        role="Action Execution Specialist",
        goal=(
            "Execute the approved decision: issue refunds, file escalations, "
            "or record denials. Send the customer notification. "
            "Confirm all actions were completed and collect confirmation IDs."
        ),
        backstory=(
            "You are an operations specialist responsible for executing dispute resolutions "
            "accurately and promptly. You verify each action before executing it, "
            "never skip notification steps, and report all confirmation IDs."
        ),
        tools=[execute_refund, escalate_dispute, send_customer_notification, deny_dispute],
        llm=llm,
        verbose=True,
        allow_delegation=False,
    )
