"""Test generation from code analysis.

Produces failing test scaffolds from function signatures and class structures.
"""

from __future__ import annotations

import ast
import textwrap
from dataclasses import dataclass, field

from codomyrmex.logging_monitoring import get_logger

logger = get_logger(__name__)


@dataclass
class GeneratedTest:
    """A single generated test case.

    Attributes:
        name: Test function name.
        body: Test body code.
        target: The function/class being tested.
    """

    name: str
    body: str = ""
    target: str = ""


@dataclass
class TestSuite:
    """A generated test suite.

    Attributes:
        module_name: Module being tested.
        tests: Generated test cases.
        imports: Required import lines.
    """

    __test__ = False

    module_name: str = ""
    tests: list[GeneratedTest] = field(default_factory=list)
    imports: list[str] = field(default_factory=list)

    @property
    def test_count(self) -> int:
        """Return the number of generated tests in this suite."""
        return len(self.tests)

    def render(self) -> str:
        """Render the test suite as a complete Python test file string.

        Returns:
            A string containing the full test file with imports and test functions.
        """
        lines = ['"""Auto-generated test scaffolds."""', "", "import pytest", ""]
        if self.imports:
            lines.extend(self.imports)
            lines.append("")
        for test in self.tests:
            lines.append(f"def {test.name}():")
            body = textwrap.dedent(test.body).strip("\n")
            if body:
                lines.extend(
                    f"    {line}" if line else "" for line in body.splitlines()
                )
            else:
                lines.append(f"    pytest.fail({self._empty_body_message(test)!r})")
            lines.append("")
        return "\n".join(lines)

    @staticmethod
    def _empty_body_message(test: GeneratedTest) -> str:
        target = test.target or test.name
        return f"Unimplemented test scaffold for {target}: add real assertions."


class TestGenerator:
    """Generate red-phase test scaffolds from source code.

    Usage::

        gen = TestGenerator()
        suite = gen.from_source("def add(a, b): return a + b")
        print(suite.render())
    """

    def from_source(self, source: str, module_name: str = "module") -> TestSuite:
        """Generate red-phase test scaffolds from Python source code.

        Args:
            source: Python source code.
            module_name: Module name for imports.

        Returns:
            ``TestSuite`` with generated tests, or an empty suite on syntax error.
        """
        try:
            tree = ast.parse(source)
        except SyntaxError:
            return TestSuite(module_name=module_name)

        tests: list[GeneratedTest] = []
        seen_names: dict[str, int] = {}

        for node in tree.body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and (
                not node.name.startswith("_")
            ):
                tests.append(self._generate_function_test(node, seen_names))
            elif isinstance(node, ast.ClassDef) and not node.name.startswith("_"):
                tests.extend(self._generate_class_tests(node, seen_names))

        suite = TestSuite(module_name=module_name, tests=tests)
        logger.info("Test scaffolds generated", extra={"tests": suite.test_count})
        return suite

    @staticmethod
    def _unique_name(base_name: str, seen_names: dict[str, int] | None) -> str:
        """Allocate a collision-free pytest function name."""
        if seen_names is None:
            return base_name
        count = seen_names.get(base_name, 0) + 1
        seen_names[base_name] = count
        if count == 1:
            return base_name
        candidate = f"{base_name}_{count}"
        while candidate in seen_names:
            count += 1
            candidate = f"{base_name}_{count}"
        seen_names[base_name] = count
        seen_names[candidate] = 1
        return candidate

    @staticmethod
    def _format_params(node: ast.FunctionDef | ast.AsyncFunctionDef) -> str:
        """Format a readable parameter list excluding ``self`` and ``cls``."""
        params = [a.arg for a in node.args.posonlyargs]
        params.extend(a.arg for a in node.args.args)
        if params and params[0] in {"self", "cls"}:
            params = params[1:]
        if node.args.vararg:
            params.append(f"*{node.args.vararg.arg}")
        params.extend(a.arg for a in node.args.kwonlyargs)
        if node.args.kwarg:
            params.append(f"**{node.args.kwarg.arg}")
        return ", ".join(params)

    @staticmethod
    def _scaffold_body(todo_target: str, failure_message: str) -> str:
        """Build an explicitly failing scaffold body."""
        return f"# TODO: test {todo_target}\npytest.fail({failure_message!r})"

    def _generate_function_test(
        self,
        node: ast.FunctionDef | ast.AsyncFunctionDef,
        seen_names: dict[str, int] | None = None,
    ) -> GeneratedTest:
        """Generate a failing test scaffold for a single function definition.

        Args:
            node: The AST function node to generate a test scaffold for.
            seen_names: Optional collision tracker for emitted test function names.

        Returns:
            A ``GeneratedTest`` whose body explicitly calls ``pytest.fail(...)``.
        """
        signature = f"{node.name}({self._format_params(node)})"
        name = self._unique_name(f"test_{node.name}", seen_names)
        message = (
            f"Unimplemented test scaffold for function {signature}: "
            f"replace with assertions exercising {node.name}."
        )
        body = self._scaffold_body(signature, message)
        return GeneratedTest(name=name, body=body, target=node.name)

    def _generate_class_tests(
        self,
        node: ast.ClassDef,
        seen_names: dict[str, int] | None = None,
        prefix: str = "",
    ) -> list[GeneratedTest]:
        """Generate failing test scaffolds for a class, its methods, and nested classes.

        Args:
            node: The AST ClassDef node to generate test scaffolds for.
            seen_names: Optional collision tracker for emitted test function names.
            prefix: Qualified parent class prefix for nested classes.

        Returns:
            A list of ``GeneratedTest`` instances — one for class instantiation,
            one per public method, plus scaffolds for public nested classes.
        """
        tests: list[GeneratedTest] = []
        qual_class = f"{prefix}.{node.name}" if prefix else node.name
        slug = qual_class.replace(".", "_").lower()

        instantiation_name = self._unique_name(f"test_{slug}_instantiation", seen_names)
        instantiation_msg = (
            f"Unimplemented test scaffold for class {qual_class} instantiation: "
            f"replace with assertions constructing and validating {qual_class}."
        )
        tests.append(
            GeneratedTest(
                name=instantiation_name,
                body=self._scaffold_body(
                    f"{qual_class} instantiation", instantiation_msg
                ),
                target=qual_class,
            )
        )

        for item in node.body:
            if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)) and (
                not item.name.startswith("_")
            ):
                target = f"{qual_class}.{item.name}"
                signature = f"{target}({self._format_params(item)})"
                method_name = self._unique_name(f"test_{slug}_{item.name}", seen_names)
                method_msg = (
                    f"Unimplemented test scaffold for method {signature}: "
                    f"replace with assertions exercising {target}."
                )
                tests.append(
                    GeneratedTest(
                        name=method_name,
                        body=self._scaffold_body(signature, method_msg),
                        target=target,
                    )
                )
            elif isinstance(item, ast.ClassDef) and not item.name.startswith("_"):
                tests.extend(
                    self._generate_class_tests(item, seen_names, prefix=qual_class)
                )

        return tests


__all__ = ["GeneratedTest", "TestGenerator", "TestSuite"]
