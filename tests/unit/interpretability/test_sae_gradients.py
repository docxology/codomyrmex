"""Check the encoded and centered paths against derivatives of the actual loss."""

import numpy as np
import pytest

from codomyrmex.interpretability.sae import SparseAutoencoder


@pytest.mark.parametrize("penalty", [0.0, 0.2])
def test_encoder_update_matches_numerical_loss_gradients(penalty):
    sae = SparseAutoencoder(d_input=2, d_features=3, lambda_l1=penalty)
    sae.W_enc[:] = [[0.8, -0.1], [-0.2, 0.7], [-0.5, -0.5]]
    sae.W_dec[:] = [[1, 0, 0.6], [0, 1, 0.8]]
    sae.b_dec[:] = [0.1, -0.2]
    sae.b_enc[:] = [0.2, 0.1, -0.5]
    x = np.array([[1.5, 0.1], [0.2, 1.0]])
    params = [sae.W_enc, sae.b_enc, sae.b_dec]
    before = [p.copy() for p in params]
    gradients = []
    delta = 1e-6
    for p in params:
        grad = np.empty_like(p)
        for idx in np.ndindex(p.shape):
            original = p[idx]
            p[idx] = original + delta
            plus = sae.loss(x)["total_loss"]
            p[idx] = original - delta
            minus = sae.loss(x)["total_loss"]
            p[idx] = original
            grad[idx] = (plus - minus) / (2 * delta)
        gradients.append(grad)

    rate = 1e-3
    initial_loss = sae.loss(x)["total_loss"]
    result = sae.train_step(x, lr=rate)
    for old, new, grad in zip(before, params, gradients, strict=True):
        np.testing.assert_allclose((old - new) / rate, grad, atol=1e-7)
    assert result["total_loss"] < initial_loss
    np.testing.assert_allclose(np.linalg.norm(sae.W_dec, axis=0), 1, atol=1e-7)
