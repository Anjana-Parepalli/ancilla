"""Shared contracts: evidence is data, never authority to change a request or pay."""

from datetime import UTC, datetime
from decimal import Decimal
from typing import Annotated, Literal
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field, StrictBool, StrictInt


def new_id() -> str:
    return str(uuid4())


def now() -> datetime:
    return datetime.now(UTC)


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid")


Money = Annotated[Decimal, Field(gt=0, max_digits=9, decimal_places=2)]
Claim = Literal["macos", "windows", "wireless", "mechanical", "typing_quality"]


class RequestInput(Contract):
    text: str = Field(min_length=3, max_length=1000)
    max_investigation_steps: int = Field(default=3, ge=0, le=3, strict=True)


class ShoppingRequest(Contract):
    id: str = Field(default_factory=new_id)
    text: str
    currency: Literal["USD"] = "USD"
    budget: Money | None = None
    budget_inclusive: bool = False
    operating_system: Literal["macos", "windows"] | None = None
    wireless: bool | None = None
    mechanical: bool | None = None
    preference: Literal["typing_quality", "value", "balanced"] = "balanced"
    missing_information: list[str] = Field(default_factory=list)
    parser_method: str = "conservative-rules-v1; no language model"


class ProductCandidate(Contract):
    id: str
    name: str
    variant: str
    offer_id: str
    merchant: str = "Ancilla fictional demo catalog"
    price: Money
    currency: Literal["USD"] = "USD"
    description: str
    color: Literal["sage", "sand", "slate"]
    typing_score: int = Field(ge=0, le=100)
    data_mode: Literal["fixture"] = "fixture"


class Evidence(Contract):
    id: str
    candidate_id: str
    claim: Claim
    value: StrictBool | StrictInt
    publisher: str
    source_group: str
    source_label: str
    source_url: str = Field(pattern=r"^/api/fixtures/evidence/[a-z0-9_-]+$")
    excerpt: str
    retrieved_at: datetime = Field(default_factory=now)
    extraction_method: Literal["curated-fixture"] = "curated-fixture"
    supersedes: list[str] = Field(default_factory=list)
    correction_reason: str | None = None
    data_mode: Literal["fixture"] = "fixture"


class ClaimAssessment(Contract):
    claim: Claim
    expected: bool
    state: Literal["supported", "contradicted", "conflicting", "unknown"]
    evidence_ids: list[str]
    source_groups: int
    method: str = "distinct-source-groups-v1; explicit corrections; no probability"


class CandidateAssessment(Contract):
    candidate_id: str
    utility: float
    quality_score: int
    value_score: float
    feasibility: Literal["eligible", "unresolved", "ineligible"]
    claims: list[ClaimAssessment]
    unresolved_claims: list[Claim]
    reasons: list[str]
    risk_notes: list[str]
    utility_method: str = "weighted fixture quality + budget headroom; heuristic, not confidence"


class InvestigationAction(Contract):
    candidate_id: str
    claim: Claim
    priority: float
    estimated_cost: int = 1
    method: str = "utility improvement × uncertainty × expected information gain / cost"


class DecisionRecord(Contract):
    id: str = Field(default_factory=new_id)
    timestamp: datetime = Field(default_factory=now)
    action: Literal["INVESTIGATE", "ASK", "RECOMMEND", "ABSTAIN"]
    rationale: str
    selected_candidate_id: str | None = None
    best_supported_candidate_id: str | None = None
    investigation: InvestigationAction | None = None
    steps_remaining: int
    assessments: list[CandidateAssessment]
    policy_version: str = "decision-aware-fixture-v1"


class TimelineEvent(Contract):
    id: str = Field(default_factory=new_id)
    timestamp: datetime = Field(default_factory=now)
    kind: Literal["request", "decision", "investigation"]
    title: str
    explanation: str
    candidate_id: str | None = None
    claim: Claim | None = None
    evidence_ids: list[str] = Field(default_factory=list)
    before_state: str | None = None
    after_state: str | None = None
    actual_cost: int = 0


class ShoppingSession(Contract):
    id: str = Field(default_factory=new_id)
    created_at: datetime = Field(default_factory=now)
    request: ShoppingRequest
    candidates: list[ProductCandidate] = Field(default_factory=list)
    evidence: list[Evidence] = Field(default_factory=list)
    decisions: list[DecisionRecord] = Field(default_factory=list)
    events: list[TimelineEvent] = Field(default_factory=list)
    max_investigation_steps: int = Field(ge=0, le=3)
    steps_used: int = 0
    attempted_investigations: list[str] = Field(default_factory=list)
    data_mode: Literal["fixture"] = "fixture"
    checkout_available: Literal[False] = False
