"""Buyability is not inferred from a ranking; this policy has no payment transition."""

from dataclasses import dataclass, field

from ..providers.catalog import CatalogProvider
from .assessment import (
    CandidateAssessment as LiveCandidateAssessment,
)
from .assessment import (
    ClaimAssessment,
    ClaimStatus,
    DecisionAction,
    Feasibility,
    ShoppingDecision,
)
from .models import CandidateAssessment, DecisionRecord, InvestigationAction, ShoppingSession
from .requirements import ShoppingRequirements


def decide(
    session: ShoppingSession,
    assessments: list[CandidateAssessment],
    provider: CatalogProvider,
) -> DecisionRecord:
    remaining = max(0, session.max_investigation_steps - session.steps_used)
    common = {"steps_remaining": remaining, "assessments": assessments}
    if session.request.missing_information:
        return DecisionRecord(
            action="ASK", rationale=" ".join(session.request.missing_information), **common
        )

    eligible = [a for a in assessments if a.feasibility == "eligible"]
    best = max(eligible, key=lambda a: a.utility) if eligible else None
    best_score = best.utility if best else 0
    common["best_supported_candidate_id"] = best.candidate_id if best else None
    actions = []
    for candidate in assessments:
        if candidate.feasibility != "unresolved" or candidate.utility <= best_score:
            continue
        for claim in candidate.unresolved_claims:
            key = f"{candidate.candidate_id}:{claim}"
            if key not in session.attempted_investigations and provider.can_investigate(
                candidate.candidate_id, claim
            ):
                actions.append(
                    InvestigationAction(
                        candidate_id=candidate.candidate_id,
                        claim=claim,
                        priority=round(candidate.utility - best_score, 1),
                    )
                )
    if remaining and actions:
        action = max(actions, key=lambda item: item.priority)
        return DecisionRecord(
            action="INVESTIGATE",
            investigation=action,
            rationale=f"Resolving {action.claim} for this higher-scoring candidate could change "
            f"the choice. Expected improvement is a heuristic {action.priority} utility points; "
            "one fixture lookup is available. Uncertainty and expected information gain are "
            "binary demo assumptions, not measured probabilities.",
            **common,
        )
    if best:
        limitation = (
            " Research budget exhausted; a higher-scoring alternative remains unresolved."
            if actions and not remaining
            else " No available investigation can improve this supported choice."
        )
        return DecisionRecord(
            action="RECOMMEND",
            selected_candidate_id=best.candidate_id,
            rationale="This candidate has the highest preference score among products that "
            "satisfy the budget and have supported required claims." + limitation,
            **common,
        )
    return DecisionRecord(
        action="ABSTAIN",
        rationale="No candidate has both an acceptable price and sufficient evidence for all "
        "hard requirements. No further worthwhile investigation is available within the budget.",
        **common,
    )

def identify_material_unknowns(
    assessments: list[LiveCandidateAssessment],
) -> dict[str, list[str]]:
    """
    Identify unresolved mandatory requirements for viable products.

    This is a conservative first-stage uncertainty filter.
    It does not yet determine whether investigation is worthwhile.
    """

    unresolved_statuses = {
        ClaimStatus.UNKNOWN,
        ClaimStatus.INSUFFICIENT,
        ClaimStatus.CONFLICTING,
    }

    result: dict[str, list[str]] = {}

    for assessment in assessments:
        if assessment.feasibility == Feasibility.VIOLATED:
            continue

        unknowns = []

        for claim in assessment.hard_constraints:
            if claim.status in unresolved_statuses:
                unknowns.append(claim.claim)

        if unknowns:
            result[assessment.product_id] = list(
                dict.fromkeys(unknowns)
            )

    return result

def investigation_candidates(
    assessments: list[LiveCandidateAssessment],
) -> dict[str, list[ClaimAssessment]]:
    """Find unresolved hard claims on non-violated candidates."""

    unresolved = {
        ClaimStatus.UNKNOWN,
        ClaimStatus.INSUFFICIENT,
        ClaimStatus.CONFLICTING,
    }

    result: dict[str, list[ClaimAssessment]] = {}

    for assessment in assessments:
        if assessment.feasibility == Feasibility.VIOLATED:
            continue

        claims = [
            claim
            for claim in assessment.hard_constraints
            if claim.status in unresolved
        ]

        if claims:
            result[assessment.product_id] = claims

    return result

@dataclass
class LivePolicyContext:
    """Operational limits and investigation history."""

    max_investigations: int = 2

    attempted_investigations: set[tuple[str, str]] = field(
        default_factory=set
    )

    investigable_claims: set[tuple[str, str]] = field(
        default_factory=set
    )

    @property
    def remaining_investigations(self) -> int:
        return max(
            0,
            self.max_investigations
            - len(self.attempted_investigations),
        )

    def can_investigate(
        self,
        product_id: str,
        claim: str,
    ) -> bool:
        key = (product_id, claim)

        return (
            self.remaining_investigations > 0
            and key not in self.attempted_investigations
            and key in self.investigable_claims
        )

def preference_profile(
    candidate: LiveCandidateAssessment,
) -> tuple[int, int, int]:
    """Summarize preference evidence without confidence scores."""

    supported = 0
    contradicted = 0
    unresolved = 0

    for claim in candidate.preferences:
        if claim.status == ClaimStatus.SUPPORTED:
            supported += 1
        elif claim.status == ClaimStatus.CONTRADICTED:
            contradicted += 1
        else:
            unresolved += 1

    return supported, contradicted, unresolved

def select_preferred_candidate(
    candidates: list[LiveCandidateAssessment],
) -> LiveCandidateAssessment | None:
    """Select a uniquely strongest candidate by preference evidence."""

    if not candidates:
        return None

    if len(candidates) == 1:
        return candidates[0]

    profiles = {
        candidate.product_id: preference_profile(candidate)
        for candidate in candidates
    }

    def dominates(a, b):
        a_supported, a_contradicted, _ = profiles[a.product_id]
        b_supported, b_contradicted, _ = profiles[b.product_id]

        return (
            a_supported >= b_supported
            and a_contradicted <= b_contradicted
            and (
                a_supported > b_supported
                or a_contradicted < b_contradicted
            )
        )

    winners = [
        candidate
        for candidate in candidates
        if all(
            candidate.product_id == other.product_id
            or dominates(candidate, other)
            for other in candidates
        )
    ]

    return winners[0] if len(winners) == 1 else None

def can_challenge_preferred(
    preferred: LiveCandidateAssessment,
    competitor: LiveCandidateAssessment,
) -> bool:
    """
    Determine whether an unresolved competitor could
    challenge the preferred supported candidate.

    Missing or conflicting preference evidence is
    treated conservatively.
    """

    preferred_preferences = {
        claim.claim: claim.status
        for claim in preferred.preferences
    }

    competitor_preferences = {
        claim.claim: claim.status
        for claim in competitor.preferences
    }

    # Without comparable preference evidence, we
    # cannot establish that the competitor is inferior.
    if not preferred_preferences:
        return True

    if preferred_preferences.keys() != competitor_preferences.keys():
        return True

    decisive = {
        ClaimStatus.SUPPORTED,
        ClaimStatus.CONTRADICTED,
    }

    if any(
        status not in decisive
        for status in (
            *preferred_preferences.values(),
            *competitor_preferences.values(),
        )
    ):
        return True

    strictly_better = False

    for claim, preferred_status in preferred_preferences.items():
        competitor_status = competitor_preferences[claim]

        # The competitor is better on this preference.
        if (
            preferred_status == ClaimStatus.CONTRADICTED
            and competitor_status == ClaimStatus.SUPPORTED
        ):
            return True

        if (
            preferred_status == ClaimStatus.SUPPORTED
            and competitor_status == ClaimStatus.CONTRADICTED
        ):
            strictly_better = True

    # Only dismiss a competitor when the preferred
    # product strictly dominates it on known preferences.
    return not strictly_better

def decide_live(
    requirements: ShoppingRequirements,
    assessments: list[LiveCandidateAssessment],
    context: LivePolicyContext | None = None,
) -> ShoppingDecision:
    """Make a conservative decision from live shopping assessments."""

    if context is None:
        context = LivePolicyContext()

    if requirements.clarification_needed:
        return ShoppingDecision(
            action=DecisionAction.ASK,
            reason=(
                "The shopping request needs clarification "
                "before products can be evaluated reliably."
            ),
            question=requirements.clarification_needed[0],
            relevant_unknowns=requirements.clarification_needed,
        )

    if not assessments:
        return ShoppingDecision(
            action=DecisionAction.ABSTAIN,
            reason=(
                "No assessed products are available. "
                "Ancilla cannot make a supported recommendation."
            ),
        )

    viable = [
        assessment
        for assessment in assessments
        if assessment.feasibility != Feasibility.VIOLATED
    ]

    if not viable:
        return ShoppingDecision(
            action=DecisionAction.ABSTAIN,
            reason=(
                "Every assessed product violates at least "
                "one mandatory requirement."
            ),
        )

    satisfied = [
        assessment
        for assessment in viable
        if assessment.feasibility == Feasibility.SATISFIED
    ]

    unresolved = [
        assessment
        for assessment in viable
        if assessment.feasibility == Feasibility.UNRESOLVED
    ]

    preferred = select_preferred_candidate(satisfied)

    materially_unresolved = unresolved

    if preferred is not None:
        materially_unresolved = [
            candidate
            for candidate in unresolved
            if can_challenge_preferred(preferred, candidate)
        ]

    if preferred is not None and not materially_unresolved:
        return ShoppingDecision(
            action=DecisionAction.RECOMMEND,
            candidate_id=preferred.product_id,
            reason=(
                "This candidate satisfies the assessed mandatory "
                "requirements and is uniquely preferred based on "
                "the available preference evidence. Catalog claims "
                "have not necessarily been independently verified."
            ),
        )

    unknowns_by_product = investigation_candidates(materially_unresolved)

    for candidate in materially_unresolved:
        for claim in unknowns_by_product.get(
            candidate.product_id, []
        ):
            if not context.can_investigate(
                candidate.product_id,
                claim.claim,
            ):
                continue

            return ShoppingDecision(
                action=DecisionAction.INVESTIGATE,
                candidate_id=candidate.product_id,
                reason=(
                    f"The mandatory requirement '{claim.claim}' "
                    "remains unresolved, and an investigation "
                    "is permitted within the operational limits."
                ),
                relevant_unknowns=[claim.claim],
                investigation_target=claim.claim,
            )

    return ShoppingDecision(
        action=DecisionAction.ABSTAIN,
        reason=(
            "Ancilla cannot select a sufficiently supported product. "
            "No unattempted mandatory-claim investigation is available "
            "within the current operational limits, or multiple "
            "supported candidates require further comparison."
        ),
    )