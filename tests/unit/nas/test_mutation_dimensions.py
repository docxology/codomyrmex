"""Feed-forward widths track the sampled parent multiplier."""

import random

import pytest

from codomyrmex.nas.search import (
    ArchConfig,
    NASSearcher,
    NASSearchSpace,
    size_heuristic_eval,
)


@pytest.mark.parametrize("multiplier", [2, 8])
def test_mutation_preserves_feed_forward_ratio(multiplier):
    space = NASSearchSpace(d_model=[64, 128], d_ff_multiplier=[multiplier])
    parent = ArchConfig(2, 64, 4, 64 * multiplier, 0.1, "relu")
    searcher = NASSearcher(space, size_heuristic_eval)
    state = random.getstate()
    try:
        random.seed(12)
        children = [searcher._mutate(parent) for _ in range(64)]
    finally:
        random.setstate(state)
    assert {child.d_model for child in children} == {64, 128}
    for child in children:
        assert child.d_ff == child.d_model * multiplier
