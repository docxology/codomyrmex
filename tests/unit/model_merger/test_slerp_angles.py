"""Weight vectors have signed directions, including at obtuse angles."""

import numpy as np
import pytest

from codomyrmex.model_merger.merger import slerp


@pytest.mark.parametrize("degrees", [120, 170, 179.999])
@pytest.mark.parametrize("t", [0.0, 0.25, 0.75, 1.0])
def test_obtuse_vectors_follow_arc_between_actual_endpoints(degrees, t):
    angle = np.deg2rad(degrees)
    a = np.array([1.0, 0.0])
    b = np.array([np.cos(angle), np.sin(angle)])
    expected = np.array([np.cos(t * angle), np.sin(t * angle)])
    np.testing.assert_allclose(slerp(a, b, t), expected, atol=1e-10)


def test_magnitude_is_interpolated_separately_from_direction():
    start = np.array([2.0, 0.0])
    end = np.array([-3.0, 3.0 * np.sqrt(3.0)])
    expected = 3.0 * np.array([np.sqrt(3.0) / 2, 0.5])
    np.testing.assert_allclose(slerp(start, end, 0.25), expected, atol=1e-10)


def test_opposite_vectors_use_linear_fallback():
    start = np.array([2.0, 0.0])
    np.testing.assert_allclose(slerp(start, -start, 0.5), [0.0, 0.0])
