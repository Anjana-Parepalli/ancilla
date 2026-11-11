import pytest

from backend.app.domain.requirements import ShoppingRequirements
from backend.app.persistence import LiveShoppingRepository
from backend.app.services.shopping import (
    InvestigationRecord,
    ShoppingResult,
)


@pytest.fixture
def repository(tmp_path):
    repo = LiveShoppingRepository(tmp_path / "test.db")
    repo.initialize()
    return repo


@pytest.fixture
def shopping_result():
    return ShoppingResult(
        requirements=ShoppingRequirements(
            search_query="wireless headphones",
            budget=200,
            currency="USD",
            hard_constraints=[],
            preferences=[],
            clarification_needed=[],
        ),
        products=[],
        assessments=[],
    )


def test_create_and_get(repository, shopping_result):
    snapshot_id = repository.create(
        shopping_result,
        owner_hash="owner-1",
    )

    result, status, version = repository.get(
        snapshot_id,
        owner_hash="owner-1",
    )

    assert result.requirements.budget == 200
    assert status == "discovered"
    assert version == 0


def test_owner_isolation(repository, shopping_result):
    snapshot_id = repository.create(
        shopping_result,
        owner_hash="owner-1",
    )

    with pytest.raises(KeyError):
        repository.get(
            snapshot_id,
            owner_hash="owner-2",
        )


def test_save_assessment(repository, shopping_result):
    snapshot_id = repository.create(
        shopping_result,
        owner_hash="owner-1",
    )

    # First reserve the snapshot.
    reserved = repository.reserve_assessment(
        snapshot_id,
        owner_hash="owner-1",
        expected_version=0,
    )

    assert reserved is True

    # Reservation increments the version to 1.
    success = repository.save_assessment(
        snapshot_id,
        owner_hash="owner-1",
        result=shopping_result,
        expected_version=1,
    )

    assert success is True

    result, status, version = repository.get(
        snapshot_id,
        owner_hash="owner-1",
    )

    assert status == "assessed"
    assert version == 2
    assert result.requirements.budget == 200


def test_stale_update_rejected(repository, shopping_result):
    snapshot_id = repository.create(
        shopping_result,
        owner_hash="owner-1",
    )

    # Reserve the assessment.
    assert repository.reserve_assessment(
        snapshot_id,
        owner_hash="owner-1",
        expected_version=0,
    )

    # The first save succeeds.
    assert repository.save_assessment(
        snapshot_id,
        owner_hash="owner-1",
        result=shopping_result,
        expected_version=1,
    )

    # Reusing the old version must fail.
    assert not repository.save_assessment(
        snapshot_id,
        owner_hash="owner-1",
        result=shopping_result,
        expected_version=1,
    )

    # Verify that the successful result remains intact.
    _, status, version = repository.get(
        snapshot_id,
        owner_hash="owner-1",
    )

    assert status == "assessed"
    assert version == 2


def test_wrong_owner_cannot_update(repository, shopping_result):
    snapshot_id = repository.create(
        shopping_result,
        owner_hash="owner-1",
    )

    assert not repository.save_assessment(
        snapshot_id,
        "owner-2",
        shopping_result,
        expected_version=0,
    )

def test_duplicate_reservation_rejected(
    repository,
    shopping_result,
):
    snapshot_id = repository.create(
        shopping_result,
        owner_hash="owner-1",
    )

    assert repository.reserve_assessment(
        snapshot_id,
        "owner-1",
        expected_version=0,
    )

    assert not repository.reserve_assessment(
        snapshot_id,
        "owner-1",
        expected_version=0,
    )

def test_failed_assessment_can_be_retried(
    repository,
    shopping_result,
):
    snapshot_id = repository.create(
        shopping_result,
        owner_hash="owner-1",
    )

    assert repository.reserve_assessment(
        snapshot_id,
        owner_hash="owner-1",
        expected_version=0,
    )

    # Simulate Gemini failing.
    assert repository.release_assessment(
        snapshot_id,
        owner_hash="owner-1",
        expected_version=1,
    )

    _, status, version = repository.get(
        snapshot_id,
        owner_hash="owner-1",
    )

    assert status == "discovered"
    assert version == 2

    # A new assessment attempt can now reserve the snapshot.
    assert repository.reserve_assessment(
        snapshot_id,
        owner_hash="owner-1",
        expected_version=2,
    )

    _, status, version = repository.get(
        snapshot_id,
        owner_hash="owner-1",
    )

    assert status == "assessing"
    assert version == 3


def create_assessed_snapshot(repository, shopping_result):
    """Create a snapshot ready for investigation."""

    snapshot_id = repository.create(
        shopping_result,
        owner_hash="owner-1",
    )

    assert repository.reserve_assessment(
        snapshot_id,
        "owner-1",
        expected_version=0,
    )

    assert repository.save_assessment(
        snapshot_id,
        "owner-1",
        shopping_result,
        expected_version=1,
    )

    return snapshot_id


def test_investigation_persists_after_reload(
    repository,
    shopping_result,
):
    snapshot_id = create_assessed_snapshot(
        repository,
        shopping_result,
    )

    assert repository.reserve_investigation(
        snapshot_id,
        "owner-1",
        expected_version=2,
    )

    updated = shopping_result.model_copy(deep=True)

    updated.investigations.append(
        InvestigationRecord(
            product_id="cubitt-test",
            claim="Supports active noise cancellation",
            outcome="assessed",
            source_url=(
                "https://cubittofficial.com/products/power-headphones"
            ),
            source_title="Cubitt Power Headphones",
            evidence_excerpt="Hybrid Active Noise Cancellation (ANC)",
            evidence_explanation="Manufacturer explicitly lists ANC.",
            finding_status="supported",
            product_match="match",
            retrieved_at="2026-11-11T08:24:34Z",
        )
    )

    assert repository.save_investigation(
        snapshot_id,
        "owner-1",
        updated,
        expected_version=3,
    )

    restored, status, version = repository.get(
        snapshot_id,
        "owner-1",
    )

    assert status == "assessed"
    assert version == 4
    assert len(restored.investigations) == 1

    record = restored.investigations[0]

    assert record.product_id == "cubitt-test"
    assert record.finding_status == "supported"
    assert record.source_url == (
        "https://cubittofficial.com/products/power-headphones"
    )


def test_duplicate_investigation_reservation_rejected(
    repository,
    shopping_result,
):
    snapshot_id = create_assessed_snapshot(
        repository,
        shopping_result,
    )

    assert repository.reserve_investigation(
        snapshot_id,
        "owner-1",
        expected_version=2,
    )

    assert not repository.reserve_investigation(
        snapshot_id,
        "owner-1",
        expected_version=2,
    )

    _, status, version = repository.get(
        snapshot_id,
        "owner-1",
    )

    assert status == "investigating"
    assert version == 3


def test_stale_investigation_save_rejected(
    repository,
    shopping_result,
):
    snapshot_id = create_assessed_snapshot(
        repository,
        shopping_result,
    )

    assert repository.reserve_investigation(
        snapshot_id,
        "owner-1",
        expected_version=2,
    )

    assert repository.save_investigation(
        snapshot_id,
        "owner-1",
        shopping_result,
        expected_version=3,
    )

    assert not repository.save_investigation(
        snapshot_id,
        "owner-1",
        shopping_result,
        expected_version=3,
    )

    _, status, version = repository.get(
        snapshot_id,
        "owner-1",
    )

    assert status == "assessed"
    assert version == 4


def test_failed_investigation_preserves_snapshot(
    repository,
    shopping_result,
):
    snapshot_id = create_assessed_snapshot(
        repository,
        shopping_result,
    )

    assert repository.reserve_investigation(
        snapshot_id,
        "owner-1",
        expected_version=2,
    )

    assert repository.release_investigation(
        snapshot_id,
        "owner-1",
        expected_version=3,
    )

    restored, status, version = repository.get(
        snapshot_id,
        "owner-1",
    )

    assert status == "assessed"
    assert version == 4
    assert restored.requirements.budget == 200
    assert restored.products == shopping_result.products
    assert restored.assessments == shopping_result.assessments
    assert restored.investigations == []


def test_failed_investigation_is_persisted(
    repository,
    shopping_result,
):
    snapshot_id = create_assessed_snapshot(
        repository,
        shopping_result,
    )

    assert repository.reserve_investigation(
        snapshot_id,
        "owner-1",
        expected_version=2,
    )

    updated = shopping_result.model_copy(deep=True)

    updated.investigations.append(
        InvestigationRecord(
            product_id="laptop-test",
            claim="Supports 32 GB RAM",
            outcome="failed",
            failure_reason="Source returned HTTP 403",
        )
    )

    assert repository.save_failed_investigation(
        snapshot_id,
        "owner-1",
        updated,
        expected_version=3,
    )

    restored, status, version = repository.get(
        snapshot_id,
        "owner-1",
    )

    assert status == "assessed"
    assert version == 4

    assert len(restored.investigations) == 1

    record = restored.investigations[0]

    assert record.product_id == "laptop-test"
    assert record.outcome == "failed"
    assert record.failure_reason == "Source returned HTTP 403"

    # A failed investigation must not alter existing assessments.
    assert restored.assessments == shopping_result.assessments