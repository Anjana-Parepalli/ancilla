"""The orchestrator depends on this interface, not on a particular vendor or model."""

import json
from pathlib import Path
from typing import Protocol

from ..domain.models import Claim, Evidence, ProductCandidate, ShoppingRequest


class CatalogProvider(Protocol):
    def discover(self, request: ShoppingRequest) -> list[ProductCandidate]: ...

    def initial_evidence(self) -> list[Evidence]: ...

    def can_investigate(self, candidate_id: str, claim: Claim) -> bool: ...

    def investigate(self, candidate_id: str, claim: Claim) -> list[Evidence]: ...


class FixtureCatalog:
    """No network calls. A correction is deliberately withheld until investigation."""

    def __init__(self, path: Path | None = None):
        path = path or Path(__file__).resolve().parents[2] / "fixtures" / "keyboards.json"
        self.data = json.loads(path.read_text())
        self.products = [ProductCandidate.model_validate(row) for row in self.data["products"]]

    def discover(self, request: ShoppingRequest) -> list[ProductCandidate]:
        return [product.model_copy(deep=True) for product in self.products]

    def initial_evidence(self) -> list[Evidence]:
        evidence = []
        for product in self.products:
            for claim, value in self.data["facts"][product.id].items():
                quality = claim == "typing_quality"
                evidence.append(
                    Evidence(
                        id=f"{product.id}-{claim}-listing",
                        candidate_id=product.id,
                        claim=claim,
                        value=value,
                        publisher="Ancilla demo ratings" if quality else "Ancilla demo catalog",
                        source_group=f"demo-{'ratings' if quality else 'catalog'}-{product.id}",
                        source_url=f"/api/fixtures/evidence/{product.id}-{claim}-listing",
                        source_label="Illustrative typing rating"
                        if quality
                        else "Fictional listing",
                        excerpt=(
                            f"{product.name}: illustrative typing score {value}/100. "
                            "This is a test input, not a measured product review."
                            if quality
                            else f"The fictional {product.name} {product.variant} listing declares "
                            f"{claim} support: {value}."
                        ),
                    )
                )
        evidence.append(Evidence.model_validate(self.data["conflict"]))
        return evidence

    def can_investigate(self, candidate_id: str, claim: Claim) -> bool:
        correction = self.data["investigation"]
        return correction["candidate_id"] == candidate_id and correction["claim"] == claim

    def investigate(self, candidate_id: str, claim: Claim) -> list[Evidence]:
        if not self.can_investigate(candidate_id, claim):
            return []
        return [Evidence.model_validate(self.data["investigation"])]

    def source(self, evidence_id: str) -> Evidence | None:
        records = [*self.initial_evidence(), Evidence.model_validate(self.data["investigation"])]
        return next((record for record in records if record.id == evidence_id), None)
