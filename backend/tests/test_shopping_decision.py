from backend.app.domain.assessment import (
    DecisionAction,
    ShoppingDecision,
)


def test_investigation_decision():
    decision = ShoppingDecision(
        action=DecisionAction.INVESTIGATE,
        reason="Compatibility is unverified.",
        candidate_id="headphones_123",
        relevant_unknowns=[
            "iPhone compatibility"
        ],
        investigation_target="Verify iPhone compatibility",
    )

    assert decision.action == DecisionAction.INVESTIGATE
    assert decision.candidate_id == "headphones_123"
    assert decision.question is None

    data = decision.model_dump(mode="json")

    assert data["action"] == "investigate"
    assert data["investigation_target"] == (
        "Verify iPhone compatibility"
    )


def test_abstain_decision():
    decision = ShoppingDecision(
        action=DecisionAction.ABSTAIN,
        reason="No products satisfy the mandatory requirements.",
    )

    assert decision.candidate_id is None
    assert decision.investigation_target is None
    assert decision.relevant_unknowns == []