"""Three ordinary specialist functions; no invented model confidence scores."""

from .models import (
    CandidateAssessment,
    Claim,
    ClaimAssessment,
    Evidence,
    ProductCandidate,
    ShoppingRequest,
)


def assess_claim(
    candidate_id: str, claim: Claim, expected: bool, evidence: list[Evidence]
) -> ClaimAssessment:
    records = [e for e in evidence if e.candidate_id == candidate_id and e.claim == claim]
    by_id = {e.id: e for e in records}
    # A correction must be explicit and from the original source group. A random
    # positive source cannot erase a negative review by declaring it superseded.
    superseded = {
        old_id
        for record in records
        if record.correction_reason
        for old_id in record.supersedes
        if old_id in by_id and by_id[old_id].source_group == record.source_group
    }
    groups: dict[str, set[bool]] = {}
    for record in records:
        if record.id not in superseded and isinstance(record.value, bool):
            groups.setdefault(record.source_group, set()).add(record.value)
    values = set().union(*groups.values()) if groups else set()
    if not values:
        state = "unknown"
    elif len(values) > 1:
        state = "conflicting"
    else:
        state = "supported" if expected in values else "contradicted"
    return ClaimAssessment(
        claim=claim,
        expected=expected,
        state=state,
        evidence_ids=[e.id for e in records],
        source_groups=len(groups),
    )


def compatibility_evaluator(
    request: ShoppingRequest, candidate: ProductCandidate, evidence: list[Evidence]
) -> list[ClaimAssessment]:
    required: list[tuple[Claim, bool]] = []
    if request.operating_system:
        required.append((request.operating_system, True))
    if request.wireless is not None:
        required.append(("wireless", request.wireless))
    if request.mechanical is not None:
        required.append(("mechanical", request.mechanical))
    return [assess_claim(candidate.id, claim, expected, evidence) for claim, expected in required]


def quality_evaluator(candidate: ProductCandidate) -> int:
    # The fixture's documented rating is an input, not an inferred probability.
    return candidate.typing_score


def value_evaluator(request: ShoppingRequest, candidate: ProductCandidate) -> tuple[bool, float]:
    if request.budget is None:
        return False, 0.0
    within_budget = (
        candidate.price <= request.budget
        if request.budget_inclusive
        else candidate.price < request.budget
    )
    headroom = max(0.0, 100 * float((request.budget - candidate.price) / request.budget))
    return within_budget, headroom


def evaluate(
    request: ShoppingRequest, candidates: list[ProductCandidate], evidence: list[Evidence]
) -> list[CandidateAssessment]:
    quality_weight = {"typing_quality": 0.8, "balanced": 0.6, "value": 0.3}[request.preference]
    assessments = []
    for candidate in candidates:
        claims = compatibility_evaluator(request, candidate, evidence)
        affordable, value = value_evaluator(request, candidate)
        quality = quality_evaluator(candidate)
        unresolved = [c.claim for c in claims if c.state in {"conflicting", "unknown"}]
        reasons = []
        if not affordable:
            reasons.append("Price does not satisfy the specified budget.")
        reasons.extend(
            f"{c.claim} requirement is contradicted." for c in claims if c.state == "contradicted"
        )
        feasibility = "ineligible" if reasons else ("unresolved" if unresolved else "eligible")
        reasons.extend(
            f"{c.claim} evidence is {c.state}."
            for c in claims
            if c.state in {"conflicting", "unknown"}
        )
        assessments.append(
            CandidateAssessment(
                candidate_id=candidate.id,
                utility=round(quality_weight * quality + (1 - quality_weight) * value, 1),
                quality_score=quality,
                value_score=round(value, 1),
                feasibility=feasibility,
                claims=claims,
                unresolved_claims=unresolved,
                reasons=reasons,
                risk_notes=[
                    *reasons,
                    "Fixture price excludes real shipping/tax; checkout unavailable.",
                ],
            )
        )
    return sorted(
        assessments, key=lambda assessment: (-assessment.utility, assessment.candidate_id)
    )
