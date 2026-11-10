import pytest

from backend.app.domain.requirements import ShoppingRequirements
from backend.app.persistence import LiveShoppingRepository
from backend.app.services.shopping import ShoppingResult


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