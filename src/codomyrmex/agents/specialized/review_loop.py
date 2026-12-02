"""Generate → scaffold → static review cycle for coding specs.

Orchestrates code generation, red-phase test scaffolding, and static review.
Generated scaffolds do not execute tests and cannot establish verification.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from codomyrmex.coding.generator import CodeBundle, CodeGenerator
from codomyrmex.coding.test_generator import TestGenerator, TestSuite
from codomyrmex.logging_monitoring import get_logger

logger = get_logger(__name__)


@dataclass
class ReviewResult:
    """Result of a static code review iteration.

    Attributes:
        iteration: Iteration number.
        approved: Whether the code was approved by executed verification.
        issues: Issues and verification blockers found.
        score: Static structural score (0-1), excluding unexecuted scaffolds.
    """

    iteration: int = 0
    approved: bool = False
    issues: list[str] = field(default_factory=list)
    score: float = 0.0


@dataclass
class ReviewLoopResult:
    """Complete result of the review loop.

    Attributes:
        converged: Whether the loop converged with verified approval.
        iterations: Total iterations executed.
        final_code: Final code bundle.
        final_tests: Final generated test scaffold suite.
        reviews: All review results.
    """

    converged: bool = False
    iterations: int = 0
    final_code: CodeBundle | None = None
    final_tests: TestSuite | None = None
    reviews: list[ReviewResult] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "converged": self.converged,
            "iterations": self.iterations,
            "functions": self.final_code.functions if self.final_code else [],
            "tests": self.final_tests.test_count if self.final_tests else 0,
        }


class ReviewLoop:
    """Generate → scaffold → static review cycle.

    Produces a code bundle and red-phase test scaffolds, then performs static
    structural checks without executing arbitrary generated code. Because test
    scaffolds are unimplemented and unexecuted, a run cannot claim verification
    or converge from scaffolds alone.

    Usage::

        loop = ReviewLoop(max_iterations=5)
        result = loop.run("Create a calculator with add and multiply")
        assert not result.converged
    """

    def __init__(
        self,
        max_iterations: int = 5,
        approval_threshold: float = 0.7,
    ) -> None:
        self._max_iterations = max_iterations
        self._approval_threshold = approval_threshold
        self._generator = CodeGenerator()
        self._test_generator = TestGenerator()

    def run(self, spec: str) -> ReviewLoopResult:
        """Run the generate-scaffold-review loop.

        Args:
            spec: Task specification.

        Returns:
            ``ReviewLoopResult`` with review history and convergence status.
        """
        result = ReviewLoopResult()
        if self._max_iterations <= 0:
            return result

        code = self._generator.generate(spec)
        tests = self._test_generator.from_source(code.source)
        previous_state: tuple[str, str] | None = None

        for i in range(self._max_iterations):
            review = self._review(code, tests, i + 1)
            result.reviews.append(review)
            result.iterations = i + 1
            result.final_code = code
            result.final_tests = tests

            if review.approved:
                result.converged = True
                logger.info("Review loop converged", extra={"iterations": i + 1})
                return result

            current_state = (code.source, tests.render())
            if i + 1 >= self._max_iterations:
                break

            next_code = self._generator.generate(spec)
            next_tests = self._test_generator.from_source(next_code.source)
            next_state = (next_code.source, next_tests.render())
            if next_state in (current_state, previous_state):
                logger.info(
                    "Review loop halted: regeneration produced unchanged artifacts",
                    extra={"iterations": result.iterations},
                )
                break

            previous_state = current_state
            code = next_code
            tests = next_tests

        return result

    def _review(
        self, code: CodeBundle, tests: TestSuite, iteration: int
    ) -> ReviewResult:
        """Perform static structural review without faking test execution."""
        issues: list[str] = []
        score = 0.0

        # Check: has functions or classes
        if code.functions or code.classes:
            score += 0.3
        else:
            issues.append("No functions or classes generated")

        # Check: code compiles
        try:
            compile(code.source, code.filename, "exec")
            score += 0.2
        except SyntaxError as e:
            issues.append(f"Syntax error: {e}")

        # Check: reasonable size
        if code.line_count >= 5:
            score += 0.2
        else:
            issues.append("Code too short")

        # Scaffolds are unimplemented and not executed: never award verification
        # score or approve solely on static generation output.
        if tests.test_count == 0:
            issues.append("No test scaffolds generated; tests were not executed")
        else:
            issues.append(
                f"Generated {tests.test_count} unimplemented test scaffold(s); "
                "tests were not executed and cannot satisfy verification"
            )

        return ReviewResult(
            iteration=iteration,
            approved=False,
            issues=issues,
            score=round(score, 4),
        )


__all__ = ["ReviewLoop", "ReviewLoopResult", "ReviewResult"]
