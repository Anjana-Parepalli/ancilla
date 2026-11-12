import json
from types import SimpleNamespace

from backend.app.domain.products import Product
from backend.app.domain.requirements import ShoppingRequirements
from backend.app.providers.gemini import GeminiClient


def test_catalog_assessment():
    client = GeminiClient.__new__(GeminiClient)
    client.model = "test-model"

    result_data = {
        "assessments": [
            {
                "product_id": "product-1",
                "hard_constraints": [
                    {
                        "claim": "Active noise cancellation",
                        "status": "supported",
                        "explanation": (
                            "The catalog lists active noise cancellation."
                        ),
                        "evidence_fields": ["key_features[0]"],
                    }
                ],
                "preferences": [],
            }
        ]
    }

    def fake_generate_content(**kwargs):
        return SimpleNamespace(
            text=json.dumps(result_data)
        )

    client.client = SimpleNamespace(
        models=SimpleNamespace(
            generate_content=fake_generate_content
        )
    )

    requirements = ShoppingRequirements(
        search_query="wireless headphones",
        budget=None,
        currency=None,
        hard_constraints=["Active noise cancellation"],
        preferences=[],
        clarification_needed=[],
    )

    products = [
        Product(
            id="product-1",
            title="Example Headphones",
            key_features=["Active noise cancellation"],
        )
    ]

    result = client.assess_catalog(requirements, products)

    assert len(result.assessments) == 1
    assert result.assessments[0].product_id == "product-1"

    claim = result.assessments[0].hard_constraints[0]

    assert claim.status == "supported"
    assert claim.evidence_fields == ["key_features[0]"]

def test_catalog_assessment_preserves_product_type_contradiction():
    client = GeminiClient.__new__(GeminiClient)
    client.model = "test-model"

    result_data = {
        "assessments": [
            {
                "product_id": "controller-1",
                "hard_constraints": [
                    {
                        "claim": "Must be an Xbox 360 console",
                        "status": "contradicted",
                        "explanation": (
                            "The listing describes a controller "
                            "rather than a game console."
                        ),
                        "evidence_fields": ["title"],
                    }
                ],
                "preferences": [],
            }
        ]
    }

    client.client = SimpleNamespace(
        models=SimpleNamespace(
            generate_content=lambda **kwargs: SimpleNamespace(
                text=json.dumps(result_data)
            )
        )
    )

    requirements = ShoppingRequirements(
        search_query="Xbox 360 console",
        budget=None,
        currency=None,
        hard_constraints=["Must be an Xbox 360 console"],
        preferences=[],
        clarification_needed=[],
    )

    products = [
        Product(
            id="controller-1",
            title="Xbox 360 Wireless Controller",
        )
    ]

    result = client.assess_catalog(requirements, products)

    claim = result.assessments[0].hard_constraints[0]

    assert claim.status == "contradicted"
    assert claim.evidence_fields == ["title"]