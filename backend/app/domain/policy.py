"""Buyability is not inferred from a ranking; this policy has no payment transition."""

from ..providers.catalog import CatalogProvider
from .models import CandidateAssessment, DecisionRecord, InvestigationAction, ShoppingSession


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
