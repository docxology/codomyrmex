"""Contradiction reports come from the engine that checked the model."""

import pytest

from codomyrmex.formal_verification.backends.base import SolverStatus
from codomyrmex.formal_verification.backends.z3_backend import Z3Backend


def test_optimizer_reports_its_own_constraint_count():
    pytest.importorskip("z3")
    backend = Z3Backend()
    backend.add_item("x = Int('x')")
    backend.add_item("solver.add(x == 3)")
    backend.add_item("optimizer.add(x < 0)")
    backend.add_item("optimizer.add(x > 0)")
    result = backend.solve_model()
    assert result.status == SolverStatus.UNSAT
    assert result.statistics["engine"] == "Optimize"
    assert result.statistics["num_constraints"] == 2
    assert result.statistics["unsat_core"] == []


def test_solver_keeps_tracked_labels():
    pytest.importorskip("z3")
    backend = Z3Backend()
    backend.add_item("x = Int('x')")
    backend.add_item("solver.assert_and_track(x < 0, 'negative')")
    backend.add_item("solver.assert_and_track(x > 0, 'positive')")
    result = backend.solve_model()
    assert result.status == SolverStatus.UNSAT
    assert result.statistics["engine"] == "Solver"
    assert set(result.statistics["unsat_core"]) == {"negative", "positive"}
