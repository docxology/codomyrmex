"""Check relative phases and excitation amplitudes before sampling."""

import math

import pytest

from codomyrmex.quantum.algorithms import w_state
from codomyrmex.quantum.circuit import QuantumCircuit
from codomyrmex.quantum.simulator import QuantumSimulator


def test_cz_changes_only_jointly_set_bits():
    simulator = QuantumSimulator()
    circuit = QuantumCircuit(3).h(0).h(1).h(2).cz(2, 0)
    simulator.run(circuit, shots=1)
    expected = [1, 1, 1, 1, 1, -1, 1, -1]
    assert simulator._state == pytest.approx([x / math.sqrt(8) for x in expected])


@pytest.mark.parametrize("n", [2, 3, 5])
def test_w_state_has_one_equal_positive_excitation_per_qubit(n):
    simulator = QuantumSimulator()
    simulator.run(w_state(n), shots=1)
    expected = [0.0] * (2**n)
    for qubit in range(n):
        expected[1 << qubit] = 1 / math.sqrt(n)
    assert simulator._state == pytest.approx(expected, abs=1e-12)
