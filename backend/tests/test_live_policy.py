from backend.app.domain.assessment import (
    CandidateAssessment,
    ClaimAssessment,
    ClaimStatus,
    DecisionAction,
    Feasibility,
)
from backend.app.domain.policy import (
    LivePolicyContext,
    can_challenge_preferred,
    decide_live,
    select_preferred_candidate,
)
from backend.app.domain.requirements import ShoppingRequirements
from backend.app.services.shopping import (
    InvestigationRecord,
    ShoppingResult,
    build_investigation_context,
)


def make_requirements(
    clarification_needed=None,
) -> ShoppingRequirements:
    return ShoppingRequirements(
        search_query="wireless headphones",
        budget=150,
        currency="USD",
        hard_constraints=["Bluetooth"],
        preferences=["Good battery life"],
        clarification_needed=clarification_needed or [],
    )


def make_candidate(
    product_id: str,
    feasibility: Feasibility,
) -> CandidateAssessment:
    return CandidateAssessment(
        product_id=product_id,
        feasibility=feasibility,
        explanation="Test assessment",
    )


def test_asks_when_clarification_is_needed():
    requirements = make_requirements(
        clarification_needed=[
            "Which device must the headphones support?"
        ]
    )

    decision = decide_live(
        requirements,
        [
            make_candidate(
                "A",
                Feasibility.SATISFIED,
            )
        ],
    )

    assert decision.action == DecisionAction.ASK
    assert decision.question == (
        "Which device must the headphones support?"
    )


def test_abstains_when_catalog_is_empty():
    decision = decide_live(
        make_requirements(),
        [],
    )

    assert decision.action == DecisionAction.ABSTAIN
    assert decision.candidate_id is None


def test_abstains_when_all_candidates_violate_constraints():
    assessments = [
        make_candidate("A", Feasibility.VIOLATED),
        make_candidate("B", Feasibility.VIOLATED),
    ]

    decision = decide_live(
        make_requirements(),
        assessments,
    )

    assert decision.action == DecisionAction.ABSTAIN
    assert decision.candidate_id is None

def test_recommends_single_satisfied_candidate():
    assessments = [
        make_candidate("A", Feasibility.SATISFIED),
        make_candidate("B", Feasibility.VIOLATED),
    ]

    decision = decide_live(
        make_requirements(),
        assessments,
    )

    assert decision.action == DecisionAction.RECOMMEND
    assert decision.candidate_id == "A"
    assert decision.investigation_target is None


def test_does_not_prematurely_recommend_with_unresolved_alternative():
    assessments = [
        make_candidate("A", Feasibility.SATISFIED),
        make_candidate("B", Feasibility.UNRESOLVED),
    ]

    decision = decide_live(
        make_requirements(),
        assessments,
    )

    assert decision.action == DecisionAction.ABSTAIN


def test_does_not_arbitrarily_select_between_satisfied_candidates():
    assessments = [
        make_candidate("A", Feasibility.SATISFIED),
        make_candidate("B", Feasibility.SATISFIED),
    ]

    decision = decide_live(
        make_requirements(),
        assessments,
    )

    assert decision.action == DecisionAction.ABSTAIN

def test_investigates_unresolved_requirement():
    from backend.app.domain.assessment import (
        ClaimAssessment,
        ClaimStatus,
    )

    candidate = CandidateAssessment(
        product_id="A",
        feasibility=Feasibility.UNRESOLVED,
        explanation="Compatibility is unverified.",
        hard_constraints=[
            ClaimAssessment(
                claim="iPhone compatibility",
                status=ClaimStatus.UNKNOWN,
                explanation="Catalog does not specify compatibility.",
            )
        ],
    )

    decision = decide_live(
        make_requirements(),
        [candidate],
        context=LivePolicyContext(
            max_investigations=2,
            investigable_claims={
                ("A", "iPhone compatibility")
            },
        ),
    )

    assert decision.action == DecisionAction.INVESTIGATE
    assert decision.candidate_id == "A"
    assert decision.investigation_target == "iPhone compatibility"


def test_abstains_when_investigation_budget_exhausted():
    from backend.app.domain.assessment import (
        ClaimAssessment,
        ClaimStatus,
    )

    candidate = CandidateAssessment(
        product_id="A",
        feasibility=Feasibility.UNRESOLVED,
        explanation="Compatibility is unverified.",
        hard_constraints=[
            ClaimAssessment(
                claim="iPhone compatibility",
                status=ClaimStatus.UNKNOWN,
                explanation="Insufficient evidence.",
            )
        ],
    )

    context = LivePolicyContext(max_investigations=0)

    decision = decide_live(
        make_requirements(),
        [candidate],
        context=context,
    )

    assert decision.action == DecisionAction.ABSTAIN


def test_does_not_repeat_attempted_investigation():
    from backend.app.domain.assessment import (
        ClaimAssessment,
        ClaimStatus,
    )

    candidate = CandidateAssessment(
        product_id="A",
        feasibility=Feasibility.UNRESOLVED,
        explanation="Compatibility remains unknown.",
        hard_constraints=[
            ClaimAssessment(
                claim="iPhone compatibility",
                status=ClaimStatus.UNKNOWN,
                explanation="Investigation was inconclusive.",
            )
        ],
    )

    context = LivePolicyContext(
        max_investigations=2,
        attempted_investigations={
            ("A", "iPhone compatibility")
        },
    )

    decision = decide_live(
        make_requirements(),
        [candidate],
        context=context,
    )

    assert decision.action == DecisionAction.ABSTAIN

def test_selects_unique_preference_winner():
    a = make_candidate("A", Feasibility.SATISFIED)
    b = make_candidate("B", Feasibility.SATISFIED)

    a.preferences = [
        ClaimAssessment(
            claim="Noise cancellation",
            status=ClaimStatus.SUPPORTED,
            explanation="Catalog supports this claim.",
        ),
        ClaimAssessment(
            claim="Battery life",
            status=ClaimStatus.SUPPORTED,
            explanation="Catalog supports this claim.",
        ),
    ]

    b.preferences = [
        ClaimAssessment(
            claim="Noise cancellation",
            status=ClaimStatus.SUPPORTED,
            explanation="Catalog supports this claim.",
        ),
        ClaimAssessment(
            claim="Battery life",
            status=ClaimStatus.UNKNOWN,
            explanation="Not established.",
        ),
    ]

    winner = select_preferred_candidate([a, b])

    assert winner is not None
    assert winner.product_id == "A"


def test_does_not_choose_between_equal_profiles():
    a = make_candidate("A", Feasibility.SATISFIED)
    b = make_candidate("B", Feasibility.SATISFIED)

    assert select_preferred_candidate([a, b]) is None


def test_recommends_unique_preference_winner():
    a = make_candidate("A", Feasibility.SATISFIED)
    b = make_candidate("B", Feasibility.SATISFIED)

    a.preferences = [
        ClaimAssessment(
            claim="Noise cancellation",
            status=ClaimStatus.SUPPORTED,
            explanation="Supported by catalog.",
        )
    ]

    b.preferences = [
        ClaimAssessment(
            claim="Noise cancellation",
            status=ClaimStatus.UNKNOWN,
            explanation="Insufficient information.",
        )
    ]

    decision = decide_live(
        make_requirements(),
        [a, b],
    )

    assert decision.action == DecisionAction.RECOMMEND
    assert decision.candidate_id == "A"


def make_investigable_shopping_result() -> ShoppingResult:
    """Create a shopping result with an unresolved mandatory claim."""

    claim = ClaimAssessment(
        claim="Supports 32 GB RAM",
        status=ClaimStatus.UNKNOWN,
        explanation="Installed memory is not established.",
    )

    candidate = CandidateAssessment(
        product_id="laptop-A",
        feasibility=Feasibility.UNRESOLVED,
        hard_constraints=[claim],
        explanation="Mandatory RAM requirement remains unresolved.",
    )

    requirements = make_requirements()
    requirements.hard_constraints = ["Supports 32 GB RAM"]

    return ShoppingResult(
        requirements=requirements,
        assessments=[candidate],
    )


def test_context_enables_unattempted_investigation():
    result = make_investigable_shopping_result()

    context = build_investigation_context(
        result,
        max_investigations=2,
    )

    assert context.can_investigate(
        "laptop-A",
        "Supports 32 GB RAM",
    )

    decision = decide_live(
        result.requirements,
        result.assessments,
        context=context,
    )

    assert decision.action == DecisionAction.INVESTIGATE
    assert decision.candidate_id == "laptop-A"
    assert decision.investigation_target == "Supports 32 GB RAM"


def test_context_excludes_previously_attempted_claim():
    result = make_investigable_shopping_result()

    result.investigations.append(
        InvestigationRecord(
            product_id="laptop-A",
            claim="Supports 32 GB RAM",
            outcome="failed",
            failure_reason="Source returned HTTP 403",
        )
    )

    context = build_investigation_context(
        result,
        max_investigations=2,
    )

    assert not context.can_investigate(
        "laptop-A",
        "Supports 32 GB RAM",
    )

    decision = decide_live(
        result.requirements,
        result.assessments,
        context=context,
    )

    assert decision.action == DecisionAction.ABSTAIN


def test_context_enforces_total_investigation_budget():
    result = make_investigable_shopping_result()

    result.investigations.extend([
        InvestigationRecord(
            product_id="laptop-B",
            claim="Supports Wi-Fi 6",
            outcome="failed",
            failure_reason="Source unavailable",
        ),
        InvestigationRecord(
            product_id="laptop-C",
            claim="Supports USB-C charging",
            outcome="assessed",
        ),
    ])

    context = build_investigation_context(
        result,
        max_investigations=2,
    )

    assert context.remaining_investigations == 0

    assert not context.can_investigate(
        "laptop-A",
        "Supports 32 GB RAM",
    )

    decision = decide_live(
        result.requirements,
        result.assessments,
        context=context,
    )

    assert decision.action == DecisionAction.ABSTAIN

def test_recommends_when_unresolved_competitor_is_dominated():
    preferred = make_candidate("A", Feasibility.SATISFIED)
    competitor = make_candidate("B", Feasibility.UNRESOLVED)

    preferred.preferences = [
        ClaimAssessment(
            claim="Noise cancellation",
            status=ClaimStatus.SUPPORTED,
            explanation="Supported.",
        )
    ]

    competitor.preferences = [
        ClaimAssessment(
            claim="Noise cancellation",
            status=ClaimStatus.CONTRADICTED,
            explanation="Not supported.",
        )
    ]

    decision = decide_live(
        make_requirements(),
        [preferred, competitor],
    )

    assert decision.action == DecisionAction.RECOMMEND
    assert decision.candidate_id == "A"


def test_does_not_dismiss_competitor_with_unknown_preferences():
    preferred = make_candidate("A", Feasibility.SATISFIED)
    competitor = make_candidate("B", Feasibility.UNRESOLVED)

    preferred.preferences = [
        ClaimAssessment(
            claim="Noise cancellation",
            status=ClaimStatus.SUPPORTED,
            explanation="Supported.",
        )
    ]

    competitor.preferences = [
        ClaimAssessment(
            claim="Noise cancellation",
            status=ClaimStatus.UNKNOWN,
            explanation="Unknown.",
        )
    ]

    assert can_challenge_preferred(preferred, competitor)


def test_does_not_dismiss_competitor_with_better_preference():
    preferred = make_candidate("A", Feasibility.SATISFIED)
    competitor = make_candidate("B", Feasibility.UNRESOLVED)

    preferred.preferences = [
        ClaimAssessment(
            claim="Noise cancellation",
            status=ClaimStatus.CONTRADICTED,
            explanation="Not supported.",
        )
    ]

    competitor.preferences = [
        ClaimAssessment(
            claim="Noise cancellation",
            status=ClaimStatus.SUPPORTED,
            explanation="Supported.",
        )
    ]

    assert can_challenge_preferred(preferred, competitor)