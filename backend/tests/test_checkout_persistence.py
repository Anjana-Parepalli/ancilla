import sqlite3
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from backend.app.checkout_persistence import CheckoutRepository
from backend.app.domain.assessment import (
    DecisionAction,
    ShoppingDecision,
)
from backend.app.domain.controlled_offers import ControlledOffer
from backend.app.domain.products import Product
from backend.app.domain.requirements import ShoppingRequirements
from backend.app.main import create_app
from backend.app.persistence import LiveShoppingRepository
from backend.app.services.shopping import ShoppingResult


def make_result(action=DecisionAction.RECOMMEND):
    return ShoppingResult(
        requirements=ShoppingRequirements(
            search_query="test headphones",
            budget=100,
            currency="USD",
            hard_constraints=[],
            preferences=[],
            clarification_needed=[],
        ),
        products=[
            Product(id="p1", title="Test Headphones"),
        ],
        decision=ShoppingDecision(
            action=action,
            reason="Test decision",
            candidate_id="p1",
        ),
    )


def make_offer(product_id="p1"):
    return ControlledOffer(
        offer_id="offer-1",
        merchant_id="ancilla-sandbox",
        product_id=product_id,
        product_title="Test Headphones",
        currency="USD",
        unit_price=Decimal("49.99"),
    )


@pytest.fixture
def repositories(tmp_path):
    path = tmp_path / "checkout.db"

    shopping = LiveShoppingRepository(path)
    shopping.initialize()

    checkout = CheckoutRepository(path)
    checkout.initialize()

    return shopping, checkout, path


def create_assessed_snapshot(shopping, result, owner="owner-a"):
    snapshot_id = shopping.create(result, owner)

    # Set up an already-assessed snapshot without external providers.
    with sqlite3.connect(shopping.path) as connection:
        connection.execute(
            """
            UPDATE live_shopping
            SET status = 'assessed'
            WHERE id = ?
            """,
            (snapshot_id,),
        )

    return snapshot_id


def test_issues_and_persists_manifest(repositories):
    shopping, checkout, path = repositories
    snapshot_id = create_assessed_snapshot(shopping, make_result())

    manifest = checkout.issue(
        snapshot_id,
        "owner-a",
        "offer-1",
        {"offer-1": make_offer()},
    )

    assert manifest.product_id == "p1"
    assert manifest.total == Decimal("49.99")

    with sqlite3.connect(path) as connection:
        row = connection.execute(
            """
            SELECT snapshot_id, snapshot_version, status
            FROM checkout_manifests
            WHERE id = ?
            """,
            (str(manifest.manifest_id),),
        ).fetchone()

    assert row == (snapshot_id, 0, "issued")


def test_rejects_different_browser(repositories):
    shopping, checkout, _ = repositories
    snapshot_id = create_assessed_snapshot(shopping, make_result())

    with pytest.raises(KeyError):
        checkout.issue(
            snapshot_id,
            "owner-b",
            "offer-1",
            {"offer-1": make_offer()},
        )


@pytest.mark.parametrize(
    "action",
    [
        DecisionAction.INVESTIGATE,
        DecisionAction.ABSTAIN,
        DecisionAction.ASK,
    ],
)
def test_rejects_non_recommendation(repositories, action):
    shopping, checkout, _ = repositories
    snapshot_id = create_assessed_snapshot(
        shopping,
        make_result(action),
    )

    with pytest.raises(ValueError, match="RECOMMEND"):
        checkout.issue(
            snapshot_id,
            "owner-a",
            "offer-1",
            {"offer-1": make_offer()},
        )


def test_rejects_unregistered_offer(repositories):
    shopping, checkout, _ = repositories
    snapshot_id = create_assessed_snapshot(shopping, make_result())

    with pytest.raises(ValueError, match="not authorized"):
        checkout.issue(
            snapshot_id,
            "owner-a",
            "unknown-offer",
            {},
        )


def test_rejects_unassessed_snapshot(repositories):
    shopping, checkout, _ = repositories
    snapshot_id = shopping.create(make_result(), "owner-a")

    with pytest.raises(ValueError, match="assessed"):
        checkout.issue(
            snapshot_id,
            "owner-a",
            "offer-1",
            {"offer-1": make_offer()},
        )


def test_rejects_wrong_product(repositories):
    shopping, checkout, _ = repositories
    snapshot_id = create_assessed_snapshot(shopping, make_result())

    with pytest.raises(
        ValueError,
        match="Product is not the recommended candidate",
    ):
        checkout.issue(
            snapshot_id,
            "owner-a",
            "offer-1",
            {"offer-1": make_offer(product_id="p2")},
        )


def test_failed_issuance_does_not_persist(repositories):
    shopping, checkout, path = repositories
    snapshot_id = create_assessed_snapshot(
        shopping,
        make_result(DecisionAction.ABSTAIN),
    )

    with pytest.raises(ValueError):
        checkout.issue(
            snapshot_id,
            "owner-a",
            "offer-1",
            {"offer-1": make_offer()},
        )

    with sqlite3.connect(path) as connection:
        count = connection.execute(
            "SELECT COUNT(*) FROM checkout_manifests"
        ).fetchone()[0]

    assert count == 0


def test_manifest_endpoint_rejects_unregistered_offer(
    tmp_path,
    monkeypatch,
):
    database_path = tmp_path / "api-checkout.db"
    offers_path = tmp_path / "controlled_offers.json"

    monkeypatch.setenv(
        "ANCILLA_CONTROLLED_OFFERS_PATH",
        str(offers_path),
    )

    app = create_app(database_path=database_path)

    with TestClient(app) as client:
        response = client.post(
            "/api/checkout/manifests",
            json={
                "snapshot_id": "00000000-0000-4000-8000-000000000001",
                "offer_id": "unregistered-offer",
            },
        )

        assert response.status_code == 404
        assert response.json()["detail"] == (
            "Session not found in this browser."
        )


def test_order_creation_reservation_is_single_use(repositories):
    shopping, checkout, _ = repositories
    snapshot_id = create_assessed_snapshot(
        shopping,
        make_result(),
    )

    manifest = checkout.issue(
        snapshot_id,
        "owner-a",
        "offer-1",
        {"offer-1": make_offer()},
    )

    reserved = checkout.reserve_order_creation(
        str(manifest.manifest_id),
        "owner-a",
    )

    assert reserved.manifest_id == manifest.manifest_id

    with pytest.raises(ValueError, match="not available"):
        checkout.reserve_order_creation(
            str(manifest.manifest_id),
            "owner-a",
        )


def test_order_creation_rejects_other_browser(repositories):
    shopping, checkout, _ = repositories
    snapshot_id = create_assessed_snapshot(
        shopping,
        make_result(),
    )

    manifest = checkout.issue(
        snapshot_id,
        "owner-a",
        "offer-1",
        {"offer-1": make_offer()},
    )

    with pytest.raises(KeyError):
        checkout.reserve_order_creation(
            str(manifest.manifest_id),
            "owner-b",
        )


def test_records_paypal_order_once(repositories):
    shopping, checkout, path = repositories

    snapshot_id = create_assessed_snapshot(
        shopping,
        make_result(),
    )

    manifest = checkout.issue(
        snapshot_id,
        "owner-a",
        "offer-1",
        {"offer-1": make_offer()},
    )

    manifest_id = str(manifest.manifest_id)

    checkout.reserve_order_creation(
        manifest_id,
        "owner-a",
    )

    checkout.record_paypal_order(
        manifest_id,
        "owner-a",
        "PAYPAL-ORDER-123",
    )

    with sqlite3.connect(path) as connection:
        row = connection.execute(
            """
            SELECT status, paypal_order_id
            FROM checkout_manifests
            WHERE id = ?
            """,
            (manifest_id,),
        ).fetchone()

    assert row == (
        "awaiting_approval",
        "PAYPAL-ORDER-123",
    )

    with pytest.raises(ValueError, match="could not be recorded"):
        checkout.record_paypal_order(
            manifest_id,
            "owner-a",
            "PAYPAL-ORDER-456",
        )