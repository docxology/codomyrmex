from collections import defaultdict
from dataclasses import dataclass
from typing import Any

import numpy as np

from codomyrmex.exceptions.cerebrum import InferenceError, NetworkStructureError
from codomyrmex.logging_monitoring import get_logger

logger = get_logger(__name__)


@dataclass
class Distribution:
    """Represents a probability distribution."""

    values: list[Any]
    probabilities: list[float]

    def __post_init__(self):
        """Normalize probabilities."""
        total = sum(self.probabilities)
        if total > 0:
            self.probabilities = [p / total for p in self.probabilities]

    def sample(self, n: int = 1) -> list[Any]:
        """Sample from the distribution.

        Args:
            n: Number of samples

        Returns:
            list of samples
        """
        return np.random.choice(self.values, size=n, p=self.probabilities).tolist()

    def expectation(self) -> float:
        """Compute expectation if values are numeric."""
        if not all(isinstance(v, (int, float)) for v in self.values):
            raise ValueError("Cannot compute expectation for non-numeric values")
        return sum(v * p for v, p in zip(self.values, self.probabilities, strict=False))

    def mode(self) -> Any:
        """Get the most probable value."""
        max_idx = np.argmax(self.probabilities)
        return self.values[max_idx]


class BayesianNetwork:
    """Represents a Bayesian network (probabilistic graphical model)."""

    def __init__(self, name: str = "bayesian_network"):
        """Initialize Bayesian network.

        Args:
            name: Network name
        """
        self.name = name
        self.nodes: dict[str, dict[str, Any]] = {}
        self.edges: dict[str, list[str]] = defaultdict(list)
        self.parents: dict[str, list[str]] = defaultdict(list)
        self.cpt: dict[
            str, dict[tuple, Distribution]
        ] = {}  # Conditional probability tables
        self.logger = get_logger(__name__)

    def add_node(
        self, node: str, values: list[Any], prior: list[float] | None = None
    ) -> None:
        """Add a node to the network.

        Args:
            node: Node name
            values: Possible values for the node
            prior: Prior probabilities (uniform if None)
        """
        if node in self.nodes:
            raise NetworkStructureError(f"Node {node} already exists")

        if prior is None:
            prior = [1.0 / len(values)] * len(values)

        if len(prior) != len(values):
            raise NetworkStructureError(
                "Prior probabilities must match number of values"
            )

        self.nodes[node] = {"values": values, "prior": prior}
        self.edges[node] = []
        self.cpt[node] = {}

        # Create default CPT entry (no parents)
        self.cpt[node][()] = Distribution(values, prior.copy())

        self.logger.debug("Added node %s", node)

    def add_edge(self, parent: str, child: str) -> None:
        """Add a directed edge from parent to child.

        Args:
            parent: Parent node name
            child: Child node name
        """
        if parent not in self.nodes:
            raise NetworkStructureError(f"Parent node {parent} does not exist")
        if child not in self.nodes:
            raise NetworkStructureError(f"Child node {child} does not exist")

        if child in self.edges[parent]:
            raise NetworkStructureError(f"Edge from {parent} to {child} already exists")

        self.edges[parent].append(child)
        self.parents[child].append(parent)
        self.logger.debug("Added edge %s -> %s", parent, child)

    def set_cpt(self, node: str, cpt: dict[tuple, dict[Any, float]]) -> None:
        """set conditional probability table for a node.

        Args:
            node: Node name
            cpt: Conditional probability table mapping parent value tuples to value probabilities
        """
        if node not in self.nodes:
            raise NetworkStructureError(f"Node {node} does not exist")

        node_values = self.nodes[node]["values"]
        parent_nodes = self.parents[node]

        # Convert CPT to Distribution objects
        distributions = {}
        for parent_config, value_probs in cpt.items():
            if len(parent_config) != len(parent_nodes):
                raise NetworkStructureError(
                    f"CPT parent configuration length mismatch for {node}"
                )

            # Ensure all values are covered
            probs = [value_probs.get(v, 0.0) for v in node_values]
            distributions[parent_config] = Distribution(node_values, probs)

        self.cpt[node] = distributions
        self.logger.debug("set CPT for node %s", node)

    def get_topological_order(self) -> list[str]:
        """Get nodes in topological order (parents before children).

        Returns:
            list of node names in topological order
        """
        visited = set()
        temp_visited = set()
        order = []

        def visit(node: str):
            if node in temp_visited:
                raise NetworkStructureError(
                    f"Cycle detected in Bayesian network involving node {node}"
                )
            if node in visited:
                return

            temp_visited.add(node)
            for parent in self.parents[node]:
                visit(parent)

            temp_visited.remove(node)
            visited.add(node)
            order.append(node)

        for node in self.nodes:
            visit(node)

        return order

    def to_dict(self) -> dict[str, Any]:
        """Convert network to dictionary."""
        return {
            "name": self.name,
            "nodes": self.nodes,
            "edges": dict(self.edges.items()),
            "parents": dict(self.parents.items()),
            # CPT serialization would need custom handling
        }


class InferenceEngine:
    """Performs probabilistic inference on Bayesian networks."""

    def __init__(self, network: BayesianNetwork, method: str = "variable_elimination"):
        """Initialize inference engine.

        Args:
            network: Bayesian network
            method: Inference method ("variable_elimination", "mcmc", "belief_propagation")
        """
        self.network = network
        self.method = method
        self.logger = get_logger(__name__)

    def infer(
        self, query: dict[str, Any], evidence: dict[str, Any] | None = None
    ) -> dict[str, Distribution]:
        """Perform inference to compute posterior distributions.

        Args:
            query: Variables to query (dict of variable -> None or desired value)
            evidence: Observed evidence (dict of variable -> value)

        Returns:
            Dictionary of variable -> posterior distribution

        Raises:
            InferenceError: Exact inference cannot condition a posterior on
                unknown variables or evidence with zero probability.
        """
        evidence = evidence or {}

        if self.method == "variable_elimination":
            return self._variable_elimination(query, evidence)
        if self.method == "mcmc":
            return self._mcmc_inference(query, evidence)
        raise InferenceError(f"Unknown inference method: {self.method}")

    def _conditioned_factor(
        self, node: str, observed: dict[str, int], position: dict[str, int]
    ) -> tuple[tuple[str, ...], np.ndarray]:
        """Build a log factor with observed domain indices fixed before allocation."""
        nodes = self.network.nodes
        parents = self.network.parents[node]
        free = [parent for parent in parents if parent not in observed]
        free.sort(key=position.__getitem__)
        scope = tuple(free) if node in observed else (*free, node)
        shape = tuple(len(nodes[name]["values"]) for name in scope)
        # Missing CPT rows use the uniform distribution over the full child domain.
        table = np.full(shape, 1.0 / len(nodes[node]["values"]))

        # Axes follow topological order for broadcasting, but CPT keys always
        # follow edge insertion order, including the fixed parents.
        indices = {p: observed[p] for p in parents if p in observed}
        for index in np.ndindex(shape[: len(free)]):
            indices.update(zip(free, index, strict=True))
            key = tuple(nodes[p]["values"][indices[p]] for p in parents)
            row = self.network.cpt[node].get(key)
            if row is not None:
                table[index] = (
                    row.probabilities[observed[node]]
                    if node in observed
                    else row.probabilities
                )
        # A fully observed family contributes a scalar, including log(0).
        with np.errstate(divide="ignore"):
            np.log(table, out=table)
        return scope, table

    def _variable_elimination(
        self, query: dict[str, Any], evidence: dict[str, Any]
    ) -> dict[str, Distribution]:
        """Simple variable elimination (exact inference for small networks).

        Args:
            query: Variables to query
            evidence: Observed evidence

        Returns:
            Posterior distributions
        """
        for var in query:
            if var not in self.network.nodes:
                raise InferenceError(f"Query variable {var} not in network")
        observed: dict[str, int] = {}
        for var, value in evidence.items():
            if var not in self.network.nodes:
                raise InferenceError(f"Evidence variable {var} not in network")
            try:
                observed[var] = self.network.nodes[var]["values"].index(value)
            except ValueError as exc:
                raise InferenceError(
                    f"Evidence has zero probability for {var}"
                ) from exc
        if not query and not evidence:
            return {}

        order = self.network.get_topological_order()
        # Unobserved descendants outside the query sum to one. Avoid building
        # their tables, which may contain many irrelevant parent combinations.
        required = set(query) | set(evidence)
        for node in reversed(order):
            if node in required:
                required.update(self.network.parents[node])
        order = [node for node in order if node in required]
        position = {node: index for index, node in enumerate(order)}
        domains = {node: self.network.nodes[node]["values"] for node in order}
        factors = [self._conditioned_factor(node, observed, position) for node in order]
        free_order = [node for node in order if node not in observed]
        targets = [name for name in query if name not in observed]
        posteriors: dict[str, list[float]] = {}
        # When every requested value is observed, eliminate all remaining
        # variables once to check joint support before returning point masses.
        for target in targets or [None]:
            active = factors.copy()
            for hidden in reversed(free_order):
                if hidden == target:
                    continue
                # Sum out a variable only after multiplying every factor that
                # contains it, including likelihoods from observed descendants.
                bucket = [factor for factor in active if hidden in factor[0]]
                active = [factor for factor in active if hidden not in factor[0]]
                names = {name for axes, _ in bucket for name in axes}
                scope = tuple(sorted(names, key=position.__getitem__))
                log_joint = np.zeros(tuple(len(domains[n]) for n in scope))
                for axes, log_table in bucket:
                    shape = tuple(len(domains[n]) if n in axes else 1 for n in scope)
                    log_joint += log_table.reshape(shape)
                reduced = np.logaddexp.reduce(log_joint, axis=scope.index(hidden))
                active.append((tuple(n for n in scope if n != hidden), reduced))

            weight_shape = () if target is None else (len(domains[target]),)
            log_weights = np.zeros(weight_shape)
            for _, factor in active:
                log_weights += factor
            peak = log_weights.max()
            if peak == -np.inf:
                raise InferenceError("Evidence has zero probability")
            if target is not None:
                posteriors[target] = np.exp(log_weights - peak).tolist()

        results = {}
        for var in query:
            if var in observed:
                probabilities = [0.0] * len(domains[var])
                probabilities[observed[var]] = 1.0
            else:
                probabilities = posteriors[var]
            results[var] = Distribution(domains[var], probabilities)
        return results

    def _compute_joint_probability(self, assignment: dict[str, Any]) -> float:
        """Compute joint probability of a complete assignment.

        Args:
            assignment: Complete variable assignment

        Returns:
            Joint probability
        """
        prob = 1.0
        topo_order = self.network.get_topological_order()

        for node in topo_order:
            if node not in assignment:
                # If a node is missing from assignment, we can't compute a joint for it.
                # However, for our purposes in VE or MCMC, we usually have full assignments for the current scope.
                continue

            node_value = assignment[node]
            parents = self.network.parents[node]

            if not parents:
                # Root node - use prior
                prior = self.network.nodes[node]["prior"]
                values = self.network.nodes[node]["values"]
                if node_value in values:
                    idx = values.index(node_value)
                    prob *= prior[idx]
                else:
                    prob *= 0.0
            else:
                # Get parent configuration
                # All parents must be in assignment for this to work
                if any(p not in assignment for p in parents):
                    # This shouldn't happen with topological order and full assignment
                    continue

                parent_config = tuple(assignment[p] for p in parents)
                cpt = self.network.cpt.get(node, {})
                dist = cpt.get(parent_config)

                if dist is None:
                    # Use uniform if CPT entry missing
                    values = self.network.nodes[node]["values"]
                    prob *= 1.0 / len(values)
                else:
                    # Get probability for node value
                    values = dist.values
                    if node_value in values:
                        idx = values.index(node_value)
                        prob *= dist.probabilities[idx]
                    else:
                        prob *= 0.0

        return prob

    def _mcmc_inference(
        self, query: dict[str, Any], evidence: dict[str, Any], n_samples: int = 10000
    ) -> dict[str, Distribution]:
        """MCMC-based approximate inference.

        Args:
            query: Variables to query
            evidence: Observed evidence
            n_samples: Number of MCMC samples

        Returns:
            Posterior distributions
        """
        # Simplified MCMC - in practice would use proper Gibbs sampling or Metropolis-Hastings
        results = {}

        for var in query:
            if var not in self.network.nodes:
                raise InferenceError(f"Query variable {var} not in network")

            values = self.network.nodes[var]["values"]
            counts = defaultdict(int)

            # Sample from posterior
            for _ in range(n_samples):
                sample = self._gibbs_sample(evidence, var)
                if var in sample:
                    counts[sample[var]] += 1

            # Convert counts to probabilities
            total = sum(counts.values())
            if total == 0:
                probabilities = [1.0 / len(values)] * len(values)
            else:
                probabilities = [counts.get(v, 0) / total for v in values]

            results[var] = Distribution(values, probabilities)

        return results

    def _gibbs_sample(self, evidence: dict[str, Any], query_var: str) -> dict[str, Any]:
        """Perform one Gibbs sampling step.

        Args:
            evidence: Fixed evidence
            query_var: Variable to sample

        Returns:
            Sample assignment
        """
        assignment = evidence.copy()

        # Initialize unobserved variables
        for node in self.network.nodes:
            if node not in assignment:
                values = self.network.nodes[node]["values"]
                assignment[node] = np.random.choice(values)

        # Sample query variable given its Markov blanket
        values = self.network.nodes[query_var]["values"]
        probs = []

        for value in values:
            assignment[query_var] = value
            prob = self._compute_joint_probability(assignment)
            probs.append(prob)

        # Normalize and sample
        total = sum(probs)
        if total > 0:
            probs = [p / total for p in probs]
        else:
            probs = [1.0 / len(values)] * len(values)

        assignment[query_var] = np.random.choice(values, p=probs)
        return assignment

    def compute_marginal(
        self, variable: str, evidence: dict[str, Any] | None = None
    ) -> Distribution:
        """Compute marginal distribution of a variable.

        Args:
            variable: Variable name
            evidence: Optional evidence

        Returns:
            Marginal distribution
        """
        results = self.infer({variable: None}, evidence)
        return results[variable]

    def update_beliefs(self, evidence: dict[str, Any]) -> dict[str, Distribution]:
        """Update beliefs given new evidence.

        Args:
            evidence: New evidence

        Returns:
            Updated beliefs for all variables
        """
        # Query all variables
        query = {var: None for var in self.network.nodes if var not in evidence}
        return self.infer(query, evidence)


class PriorBuilder:
    """Constructs prior distributions from cases."""

    def __init__(self):
        """Initialize prior builder."""
        self.logger = get_logger(__name__)

    def build_prior_from_cases(
        self,
        cases: list[Any],
        variable: str,
        feature_extractor: callable,  # type: ignore
    ) -> Distribution:
        """Build prior distribution from case outcomes.

        Args:
            cases: list of cases
            variable: Variable name
            feature_extractor: Function to extract variable value from case

        Returns:
            Prior distribution
        """
        values = []
        for case in cases:
            value = feature_extractor(case)
            if value is not None:
                values.append(value)

        if not values:
            return Distribution([], [])

        # Count frequencies
        value_counts = defaultdict(int)
        for value in values:
            value_counts[value] += 1

        unique_values = list(value_counts.keys())
        counts = [value_counts[v] for v in unique_values]
        total = sum(counts)
        probabilities = [c / total for c in counts]

        return Distribution(unique_values, probabilities)
