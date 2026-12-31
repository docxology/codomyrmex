"""Per-route thresholds apply before ranking eligible matches."""

import pytest

from codomyrmex.semantic_router.router import Route, SemanticRouter


def test_route_selects_highest_eligible_score():
    router = SemanticRouter()
    # For "abc" the three cosines are approximately 0.81, 0.57 and 0.49.
    router.add_route(Route("strict", ["ab"], threshold=0.9))
    router.add_route(Route("fallback", ["a"], threshold=0.5))
    router.add_route(Route("lower", ["abcd" * 3], threshold=0.1))
    result = router.route("abc")
    assert result.matched
    assert result.route_name == "fallback"
    assert result.score == pytest.approx(97 / (97**2 + 98**2 + 99**2) ** 0.5)


def test_no_match_keeps_best_unqualified_score():
    router = SemanticRouter()
    router.add_route(Route("strict", ["ab"], threshold=0.9))
    router.add_route(Route("other", ["a"], threshold=0.8))
    result = router.route("abc")
    assert not result.matched
    assert result.route_name == "no_match"
    assert 0.8 < result.score < 0.9


def test_equal_scores_use_the_first_eligible_route_including_the_threshold():
    router = SemanticRouter()
    router.add_route(Route("strict", ["ab"], threshold=0.9))
    boundary = router.route("abc").score
    router.add_route(Route("at-boundary", ["ab"], threshold=boundary))
    router.add_route(Route("later", ["ab"], threshold=0.5))
    result = router.route("abc")
    assert result.matched
    assert result.score == boundary
    assert result.route_name == "at-boundary"
