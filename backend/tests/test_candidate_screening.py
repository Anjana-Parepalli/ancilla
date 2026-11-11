from backend.app.domain.assessment import (
    CandidateAssessment,
    Feasibility,
    screen_candidates,
)


def make_candidate(
    product_id: str,
    feasibility: Feasibility,
) -> CandidateAssessment:
    return CandidateAssessment(
        product_id=product_id,
        feasibility=feasibility,
        explanation="Test assessment",
    )


def test_excludes_violated_candidates():
    assessments = [
        make_candidate("A", Feasibility.SATISFIED),
        make_candidate("B", Feasibility.VIOLATED),
        make_candidate("C", Feasibility.UNRESOLVED),
    ]

    viable, excluded = screen_candidates(assessments)

    assert [a.product_id for a in viable] == ["A", "C"]
    assert [a.product_id for a in excluded] == ["B"]


def test_all_candidates_violate_constraints():
    assessments = [
        make_candidate("A", Feasibility.VIOLATED),
        make_candidate("B", Feasibility.VIOLATED),
    ]

    viable, excluded = screen_candidates(assessments)

    assert viable == []
    assert len(excluded) == 2


def test_unresolved_candidates_are_not_excluded():
    assessments = [
        make_candidate("A", Feasibility.UNRESOLVED),
    ]

    viable, excluded = screen_candidates(assessments)

    assert len(viable) == 1
    assert excluded == []


def test_empty_candidate_list():
    viable, excluded = screen_candidates([])

    assert viable == []
    assert excluded == []