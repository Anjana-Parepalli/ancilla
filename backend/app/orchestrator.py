"""One coordinator records each decision and spends a finite research budget."""

from .domain.evaluation import evaluate
from .domain.models import RequestInput, ShoppingSession, TimelineEvent
from .domain.policy import decide
from .domain.requirements import parse_request
from .providers.catalog import CatalogProvider


class Orchestrator:
    def __init__(self, provider: CatalogProvider, max_steps: int = 3):
        self.provider = provider
        self.max_steps = max_steps

    def record_decision(self, session: ShoppingSession) -> None:
        assessments = evaluate(session.request, session.candidates, session.evidence)
        decision = decide(session, assessments, self.provider)
        session.decisions.append(decision)
        session.events.append(
            TimelineEvent(
                kind="decision",
                title=decision.action.replace("_", " ").capitalize(),
                explanation=decision.rationale,
                candidate_id=decision.selected_candidate_id,
            )
        )

    def create(self, payload: RequestInput) -> ShoppingSession:
        request = parse_request(payload.text)
        session = ShoppingSession(
            request=request,
            max_investigation_steps=min(payload.max_investigation_steps, self.max_steps),
        )
        session.events.append(
            TimelineEvent(
                kind="request",
                title="Understand the request",
                explanation="Parsed with explicit demo rules. Missing or unsupported requirements "
                "block recommendations; typing quality and price preference are kept separate.",
            )
        )
        if not request.missing_information:
            session.candidates = self.provider.discover(request)
            session.evidence = self.provider.initial_evidence()
        self.record_decision(session)
        return session

    def run(self, session: ShoppingSession) -> ShoppingSession:
        while session.decisions[-1].action == "INVESTIGATE":
            action = session.decisions[-1].investigation
            if action is None or session.steps_used >= session.max_investigation_steps:
                break
            before = next(
                a
                for a in session.decisions[-1].assessments
                if a.candidate_id == action.candidate_id
            )
            before_claim = next(c for c in before.claims if c.claim == action.claim)
            session.attempted_investigations.append(f"{action.candidate_id}:{action.claim}")
            session.steps_used += 1  # Failed lookups still consume the budget.
            try:
                acquired = self.provider.investigate(action.candidate_id, action.claim)
                if any(
                    e.candidate_id != action.candidate_id or e.claim != action.claim
                    for e in acquired
                ):
                    raise ValueError("Investigation returned an unrelated claim")
                existing = {e.id for e in session.evidence}
                new_evidence = []
                for evidence in acquired:
                    if evidence.id not in existing:
                        new_evidence.append(evidence)
                        existing.add(evidence.id)
                session.evidence.extend(new_evidence)
                explanation = (
                    f"The lookup added {len(new_evidence)} evidence record(s). "
                    "Earlier evidence remains in the history. "
                    + " ".join(e.correction_reason for e in new_evidence if e.correction_reason)
                    if new_evidence
                    else "The lookup added no new evidence."
                )
            except (TimeoutError, ConnectionError, ValueError):
                new_evidence = []
                explanation = (
                    "The lookup failed or returned mismatched evidence. "
                    "No evidence was accepted; this attempt still counts against the budget."
                )
            after = next(
                a
                for a in evaluate(session.request, session.candidates, session.evidence)
                if a.candidate_id == action.candidate_id
            )
            after_claim = next(c for c in after.claims if c.claim == action.claim)
            session.events.append(
                TimelineEvent(
                    kind="investigation",
                    title=f"Investigate {action.claim} compatibility",
                    explanation=explanation,
                    candidate_id=action.candidate_id,
                    claim=action.claim,
                    evidence_ids=[e.id for e in new_evidence],
                    actual_cost=1,
                    before_state=before_claim.state,
                    after_state=after_claim.state,
                )
            )
            self.record_decision(session)
        return session
