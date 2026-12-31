"""Check exact marginals when factors share unobserved parents."""

import pytest

from codomyrmex.cerebrum.inference.bayesian import BayesianNetwork, InferenceEngine
from codomyrmex.exceptions.cerebrum import InferenceError


def test_marginal_and_descendant_evidence_sum_over_hidden_nodes():
    network = BayesianNetwork()
    network.add_node("A", [0, 1], prior=[0.9, 0.1])
    network.add_node("B", [0, 1])
    network.add_node("C", [0, 1])
    network.add_edge("A", "B")
    network.add_edge("B", "C")
    network.set_cpt("B", {(0,): {0: 0.8, 1: 0.2}, (1,): {0: 0.1, 1: 0.9}})
    network.set_cpt("C", {(0,): {0: 0.9, 1: 0.1}, (1,): {0: 0.2, 1: 0.8}})
    engine = InferenceEngine(network)
    assert engine.compute_marginal("B").probabilities == pytest.approx([0.73, 0.27])
    # P(C=1) = .73 * .1 + .27 * .8 = .289.
    beliefs = engine.update_beliefs({"C": 1})
    assert beliefs["A"].probabilities == pytest.approx([0.216 / 0.289, 0.073 / 0.289])
    assert beliefs["B"].probabilities == pytest.approx([0.073 / 0.289, 0.216 / 0.289])
    assert engine.compute_marginal("C", {"C": 1}).probabilities == [0.0, 1.0]


def test_cpt_parent_order_can_differ_from_node_order():
    network = BayesianNetwork()
    network.add_node("first", [0, 1], [0.8, 0.2])
    network.add_node("second", [0, 1, 2], [0.1, 0.6, 0.3])
    network.add_node("event", [False, True])
    network.add_edge("second", "event")
    network.add_edge("first", "event")
    network.set_cpt(
        "event",
        {
            (second, first): {second == 1 and first == 0: 1.0}
            for second in range(3)
            for first in range(2)
        },
    )
    engine = InferenceEngine(network)
    assert engine.compute_marginal("event").probabilities == pytest.approx([0.52, 0.48])
    assert engine.compute_marginal("first", {"event": True}).probabilities == [1.0, 0.0]
    results = engine.infer({"second": None, "event": None}, {"second": 1})
    assert results["second"].probabilities == [0.0, 1.0, 0.0]
    assert results["event"].probabilities == pytest.approx([0.2, 0.8])
    posterior = engine.compute_marginal("second", {"first": 0, "event": True})
    assert posterior.probabilities == [0.0, 1.0, 0.0]


def test_impossible_evidence_cannot_produce_a_uniform_posterior():
    network = BayesianNetwork()
    network.add_node("cause", [0, 1], prior=[0.9, 0.1])
    network.add_node("effect", [0, 1])
    network.add_edge("cause", "effect")
    network.set_cpt("effect", {(0,): {0: 1.0}, (1,): {0: 1.0}})
    engine = InferenceEngine(network)
    with pytest.raises(InferenceError, match="zero probability"):
        engine.compute_marginal("cause", {"effect": 1})
    with pytest.raises(InferenceError, match="not in network"):
        engine.compute_marginal("cause", {"missing": 0})
    assert engine.compute_marginal(
        "cause", {"effect": 0}
    ).probabilities == pytest.approx([0.9, 0.1])


def test_nonzero_rare_evidence_does_not_underflow_to_impossible():
    network = BayesianNetwork()
    network.add_node("query", [0, 1], prior=[0.8, 0.2])
    for node in ("a", "b"):
        network.add_node(node, [0, 1], prior=[1.0, 1e-200])
    engine = InferenceEngine(network)
    assert engine.compute_marginal(
        "query", {"a": 1, "b": 1}
    ).probabilities == pytest.approx([0.8, 0.2])


def test_rare_descendant_likelihoods_retain_their_relative_weight():
    network = BayesianNetwork()
    network.add_node("cause", [0, 1], prior=[0.5, 0.5])
    for node in ("a", "b"):
        network.add_node(node, [0, 1])
        network.add_edge("cause", node)
        network.set_cpt(node, {(0,): {0: 1.0, 1: 1e-200}, (1,): {0: 1.0, 1: 2e-200}})
    posterior = InferenceEngine(network).compute_marginal("cause", {"a": 1, "b": 1})
    assert posterior.probabilities == pytest.approx([0.2, 0.8])


def test_observed_chain_keeps_only_the_unobserved_tip_axis():
    # Nine binary roots keep this bounded even if evidence conditioning regresses.
    network = BayesianNetwork()
    evidence = {}
    for i in range(1, 10):
        network.add_node(f"X{i}", [0, 1])
        evidence[f"X{i}"] = 1
    for i in range(2, 10):
        node = f"Y{i}"
        network.add_node(node, [0, 1])
        network.add_edge("X1" if i == 2 else f"Y{i - 1}", node)
        network.add_edge(f"X{i}", node)
        network.set_cpt(
            node,
            {
                (left, right): {0: 0.2, 1: 0.8}
                if i == 9 and left == right == 1
                else {0: 0.5, 1: 0.5}
                for left in (0, 1)
                for right in (0, 1)
            },
        )
        if i < 9:
            evidence[node] = 1

    engine = InferenceEngine(network)
    order = network.get_topological_order()
    position = {name: i for i, name in enumerate(order)}
    # Here the binary values coincide with their domain indices.
    for name in order:
        scope, table = engine._conditioned_factor(name, evidence, position)
        assert scope == (("Y9",) if name == "Y9" else ())
        assert table.shape == ((2,) if name == "Y9" else ())
    result = engine.compute_marginal("Y9", evidence)
    assert result.probabilities == pytest.approx([0.2, 0.8])


def test_many_observed_parents_use_one_cpt_row_without_a_high_rank_tensor():
    network = BayesianNetwork()
    evidence = {f"p{i}": f"value{i}" for i in range(65)}
    network.add_node("child", ["no", "yes"])
    for parent, value in evidence.items():
        network.add_node(parent, [value])
        network.add_edge(parent, "child")
    network.set_cpt("child", {tuple(evidence.values()): {"no": 0.2, "yes": 0.8}})
    result = InferenceEngine(network).compute_marginal("child", evidence)
    assert result.probabilities == pytest.approx([0.2, 0.8])


def test_missing_row_keeps_uniform_likelihood_over_the_full_child_domain():
    network = BayesianNetwork()
    network.add_node("parent", ["known", "missing"])
    network.add_node("child", [0, 1, 2])
    network.add_edge("parent", "child")
    network.set_cpt("child", {("known",): {2: 1.0}})
    result = InferenceEngine(network).compute_marginal("parent", {"child": 2})
    assert result.probabilities == pytest.approx([0.75, 0.25])


def test_fully_observed_impossible_row_invalidates_even_an_unrelated_query():
    network = BayesianNetwork()
    network.add_node("query", [0, 1])
    network.add_node("parent", ["a", "b"])
    network.add_node("child", ["no", "yes"])
    network.add_edge("parent", "child")
    network.set_cpt("child", {("a",): {"no": 1.0}, ("b",): {"yes": 1.0}})
    engine = InferenceEngine(network)
    for target in ("query", "child"):
        with pytest.raises(InferenceError, match="zero probability"):
            engine.compute_marginal(target, {"parent": "a", "child": "yes"})
    with pytest.raises(InferenceError, match="zero probability"):
        engine.compute_marginal("child", {"parent": "unknown"})
    # update_beliefs has no remaining query variables when every node is observed.
    with pytest.raises(InferenceError, match="zero probability"):
        engine.update_beliefs({"query": 0, "parent": "a", "child": "yes"})
    assert engine.update_beliefs({"query": 0, "parent": "a", "child": "no"}) == {}


def test_observed_query_requires_joint_support_through_hidden_parent():
    network = BayesianNetwork()
    network.add_node("hidden", [0, 1])
    for name in ("left", "right"):
        network.add_node(name, ["no", "yes"])
        network.add_edge("hidden", name)
        network.set_cpt(name, {(0,): {"no": 1.0}, (1,): {"yes": 1.0}})
    engine = InferenceEngine(network)
    with pytest.raises(InferenceError, match="zero probability"):
        engine.compute_marginal("left", {"left": "no", "right": "yes"})
    result = engine.compute_marginal("left", {"left": "no", "right": "no"})
    assert result.values == ["no", "yes"]
    assert result.probabilities == [1.0, 0.0]
