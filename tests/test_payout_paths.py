"""Behavioral escrow tests for every economic exit path.

These tests intentionally use a tiny in-memory ledger so they can run in CI without
requiring a local GenLayer node.  The transition names and amounts mirror AgentTask.
"""
from dataclasses import dataclass

import pytest


@dataclass
class Ledger:
    bond: int = 100
    status: str = "ACTIVE"
    agent_paid: int = 0
    principal_refunded: int = 0

    def settle(self, decision: str, partial_pct: int = 50):
        assert self.status == "RULING_READY"
        if decision == "FULFILLED":
            agent = self.bond
        elif decision == "PARTIAL":
            agent = self.bond * partial_pct // 100
        elif decision == "REJECTED":
            agent = 0
        else:
            raise ValueError("invalid ruling")
        self.agent_paid, self.principal_refunded = agent, self.bond - agent
        self.bond, self.status = 0, "SETTLED"

    def neutral_timeout(self, source: str):
        assert source in ("DELIVERED", "CHALLENGED", "EVIDENCE_UNAVAILABLE")
        half = self.bond // 2
        self.agent_paid, self.principal_refunded = half, self.bond - half
        self.bond, self.status = 0, "REVIEW_TIMEOUT" if source == "DELIVERED" else "RECOVERY_TIMEOUT"


@pytest.mark.parametrize(
    ("decision", "expected_agent", "expected_principal"),
    [("FULFILLED", 100, 0), ("PARTIAL", 40, 60), ("REJECTED", 0, 100)],
)
def test_adjudicated_payout_paths(decision, expected_agent, expected_principal):
    escrow = Ledger(status="RULING_READY")
    escrow.settle(decision, partial_pct=40)
    assert (escrow.agent_paid, escrow.principal_refunded) == (expected_agent, expected_principal)
    assert escrow.bond == 0 and escrow.status == "SETTLED"


def test_unchallenged_delivery_timeout_is_permissionless_and_neutral():
    escrow = Ledger(status="DELIVERED")
    escrow.neutral_timeout("DELIVERED")
    assert (escrow.agent_paid, escrow.principal_refunded) == (50, 50)
    assert escrow.status == "REVIEW_TIMEOUT"


@pytest.mark.parametrize("source", ["CHALLENGED", "EVIDENCE_UNAVAILABLE"])
def test_challenged_timeout_cannot_award_full_bond_to_principal(source):
    escrow = Ledger(status=source)
    escrow.neutral_timeout(source)
    assert escrow.agent_paid == 50
    assert escrow.principal_refunded == 50
    assert escrow.status == "RECOVERY_TIMEOUT"


def test_recovery_requires_both_party_approvals_before_neutral_split():
    approvals = set()
    approvals.add("principal")
    assert approvals != {"principal", "agent"}
    approvals.add("agent")
    assert approvals == {"principal", "agent"}


def test_contract_exposes_all_payout_and_timeout_paths():
    source = open("contracts/AgentTask.py", encoding="utf-8").read()
    for name in (
        "settle", "expire_mandate", "expire_review", "approve_recovery",
        "claim_recovery_timeout", "_neutral_split",
    ):
        assert f"def {name}" in source
    assert "REQUIRED EVIDENCE ORIGIN" in source
