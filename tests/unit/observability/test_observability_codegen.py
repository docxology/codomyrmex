"""Tests for Sprint 20 (Observability) and Sprint 21 (Code Generation)."""

from __future__ import annotations

import ast
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

from codomyrmex.agents.specialized.review_loop import ReviewLoop
from codomyrmex.coding.generator import CodeBundle, CodeGenerator
from codomyrmex.coding.test_generator import GeneratedTest, TestGenerator, TestSuite
from codomyrmex.data_visualization.dashboard_export import (
    DashboardExporter,
    Panel,
)
from codomyrmex.git_operations.pr_builder import FileChange, PRBuilder
from codomyrmex.security.audit.audit_trail import AuditTrail
from codomyrmex.telemetry.alerting.alerts import (
    Alert,
    AlertEngine,
    AlertRule,
    AlertSeverity,
)
from codomyrmex.telemetry.otel import MetricCounter, Span, Tracer

# ── Tracer / MetricCounter ───────────────────────────────────────


class TestTracer:
    """Test suite for Tracer."""

    def test_start_span(self) -> None:
        t = Tracer()
        s = t.start_span("op")
        assert s.trace_id
        assert t.span_count == 1

    def test_parent_span(self) -> None:
        t = Tracer()
        parent = t.start_span("parent")
        child = t.start_span("child", parent=parent)
        assert child.parent_id == parent.span_id
        assert child.trace_id == parent.trace_id

    def test_finish(self) -> None:
        s = Span("test")
        s.finish("ok")
        assert s.duration_ms >= 0

    def test_export(self) -> None:
        t = Tracer()
        t.start_span("a")
        t.start_span("b")
        data = t.export()
        assert len(data) == 2


class TestMetricCounter:
    """Test suite for MetricCounter."""

    def test_increment(self) -> None:
        m = MetricCounter()
        m.increment("req")
        m.increment("req")
        assert m.get_counter("req") == 2.0

    def test_gauge(self) -> None:
        m = MetricCounter()
        m.gauge("conns", 42)
        assert m.get_gauge("conns") == 42


# ── AlertEngine ──────────────────────────────────────────────────


class TestAlertEngine:
    """Test suite for AlertEngine."""

    def test_fire_alert(self) -> None:
        eng = AlertEngine()
        eng.add_rule(AlertRule("high_err", "error_rate", "gt", 0.05))
        alerts = eng.evaluate({"error_rate": 0.08})
        assert len(alerts) == 1
        assert alerts[0].severity == AlertSeverity.WARNING

    def test_no_fire(self) -> None:
        eng = AlertEngine()
        eng.add_rule(AlertRule("high_err", "error_rate", "gt", 0.05))
        alerts = eng.evaluate({"error_rate": 0.01})
        assert len(alerts) == 0

    def test_handler_called(self) -> None:
        eng = AlertEngine()
        eng.add_rule(AlertRule("r", "m", "gt", 0))
        received: list[Alert] = []
        eng.on_alert(received.append)
        eng.evaluate({"m": 1.0})
        assert len(received) == 1

    def test_rule_conditions(self) -> None:
        r_lt = AlertRule("lt", "x", "lt", 10)
        assert r_lt.evaluate(5)
        r_gte = AlertRule("gte", "x", "gte", 10)
        assert r_gte.evaluate(10)


# ── AuditTrail ───────────────────────────────────────────────────


class TestAuditTrail:
    """Test suite for AuditTrail."""

    def test_record(self) -> None:
        trail = AuditTrail()
        e = trail.record("deploy", actor="agent-1")
        assert e.entry_hash
        assert trail.size == 1

    def test_chain_integrity(self) -> None:
        trail = AuditTrail()
        trail.record("a")
        trail.record("b")
        trail.record("c")
        assert trail.verify_chain()

    def test_entries_by_actor(self) -> None:
        trail = AuditTrail()
        trail.record("x", actor="alice")
        trail.record("y", actor="bob")
        assert len(trail.entries_by_actor("alice")) == 1

    def test_jsonl(self) -> None:
        trail = AuditTrail()
        trail.record("a")
        jsonl = trail.to_jsonl()
        assert "a" in jsonl


# ── DashboardExporter ────────────────────────────────────────────


class TestDashboardExporter:
    """Test suite for DashboardExporter."""

    def test_add_panel(self) -> None:
        exp = DashboardExporter()
        exp.add_panel(Panel("Rate", "graph", "req_rate"))
        assert exp.panel_count == 1

    def test_export(self) -> None:
        exp = DashboardExporter()
        exp.add_panel(Panel("P1"))
        data = exp.export()
        assert "dashboard" in data
        assert len(data["dashboard"]["panels"]) == 1

    def test_agent_dashboard(self) -> None:
        exp = DashboardExporter.agent_dashboard()
        assert exp.panel_count == 4


# ── CodeGenerator ────────────────────────────────────────────────


class TestCodeGenerator:
    """Test suite for CodeGenerator."""

    def test_generate_functions(self) -> None:
        gen = CodeGenerator()
        bundle = gen.generate("Create a calculator with add and multiply")
        assert len(bundle.functions) >= 2
        assert bundle.line_count > 5

    def test_generate_class(self) -> None:
        gen = CodeGenerator()
        bundle = gen.generate("Build a class with save and load")
        assert len(bundle.classes) >= 1

    def test_empty_spec(self) -> None:
        gen = CodeGenerator()
        bundle = gen.generate("do something")
        assert "main" in bundle.functions

    def test_bundle_to_dict(self) -> None:
        b = CodeBundle(filename="x.py", functions=["a"])
        d = b.to_dict()
        assert d["filename"] == "x.py"


# ── TestGenerator ────────────────────────────────────────────────


class TestTestGenerator:
    """Test suite for Generator."""

    def test_from_source(self) -> None:
        gen = TestGenerator()
        suite = gen.from_source("def greet(name): return f'Hello {name}'")
        assert suite.test_count == 1
        assert suite.tests[0].name == "test_greet"
        assert suite.tests[0].target == "greet"
        assert "pytest.fail(" in suite.tests[0].body
        assert "assert True" not in suite.tests[0].body

    def test_invalid_source_returns_empty_suite(self) -> None:
        gen = TestGenerator()
        suite = gen.from_source("def broken(:", module_name="broken_mod")
        assert isinstance(suite, TestSuite)
        assert suite.module_name == "broken_mod"
        assert suite.test_count == 0
        assert suite.tests == []

    def test_class_tests(self) -> None:
        gen = TestGenerator()
        source = "class Foo:\n    def bar(self): pass\n    def baz(self): pass"
        suite = gen.from_source(source)
        assert suite.test_count == 3  # instantiation + 2 methods
        names = [t.name for t in suite.tests]
        assert names == [
            "test_foo_instantiation",
            "test_foo_bar",
            "test_foo_baz",
        ]
        assert all(isinstance(t, GeneratedTest) for t in suite.tests)

    def test_no_name_collisions_across_classes_and_functions(self) -> None:
        gen = TestGenerator()
        source = (
            "def run(x):\n"
            "    return x\n"
            "\n"
            "def foo_bar():\n"
            "    return 1\n"
            "\n"
            "class Foo:\n"
            "    def bar(self, y):\n"
            "        return y\n"
            "    def _private(self):\n"
            "        return None\n"
            "\n"
            "class foo:\n"
            "    def bar(self):\n"
            "        return 2\n"
        )
        suite = gen.from_source(source, module_name="collision_mod")
        assert suite.test_count == 6
        names = [t.name for t in suite.tests]
        assert len(names) == len(set(names))

        rendered = suite.render()
        parsed = ast.parse(rendered)
        emitted_defs = [n.name for n in parsed.body if isinstance(n, ast.FunctionDef)]
        assert emitted_defs == names

    def test_render(self) -> None:
        gen = TestGenerator()
        suite = gen.from_source("def hello(): pass")
        rendered = suite.render()
        assert "def test_hello():" in rendered
        assert "pytest.fail(" in rendered
        assert "assert True" not in rendered
        assert "hello" in rendered

    def test_rendered_suite_fails_explicitly_in_child_pytest(
        self, tmp_path: Path
    ) -> None:
        gen = TestGenerator()
        source = (
            "def compute_total(price, qty):\n"
            "    return price * qty\n"
            "\n"
            "def widget_reset():\n"
            "    return None\n"
            "\n"
            "class Widget:\n"
            "    def reset(self, force=False):\n"
            "        return force\n"
            "    def render(self):\n"
            "        return 'ok'\n"
            "    def _helper(self):\n"
            "        return None\n"
        )
        suite = gen.from_source(source, module_name="widgets")
        assert suite.test_count == 5

        rendered = suite.render()
        parsed = ast.parse(rendered)
        emitted_defs = [n.name for n in parsed.body if isinstance(n, ast.FunctionDef)]
        assert len(emitted_defs) == suite.test_count
        assert len(set(emitted_defs)) == suite.test_count

        test_file = tmp_path / "test_generated_widgets.py"
        junit_xml = tmp_path / "junit.xml"
        test_file.write_text(rendered, encoding="utf-8")

        proc = subprocess.run(
            [
                sys.executable,
                "-m",
                "pytest",
                "-q",
                "-o",
                "addopts=",
                f"--junitxml={junit_xml}",
                str(test_file),
            ],
            cwd=tmp_path,
            capture_output=True,
            text=True,
            timeout=60,
        )

        assert proc.returncode == int(pytest.ExitCode.TESTS_FAILED), (
            f"Expected pytest TESTS_FAILED, got {proc.returncode}.\n"
            f"stdout:\n{proc.stdout}\nstderr:\n{proc.stderr}"
        )
        assert junit_xml.is_file()

        root = ET.fromstring(junit_xml.read_text(encoding="utf-8"))
        testsuite = root if root.tag == "testsuite" else root.find("testsuite")
        assert testsuite is not None
        assert int(testsuite.attrib["tests"]) == suite.test_count
        assert int(testsuite.attrib["failures"]) == suite.test_count
        assert int(testsuite.attrib["errors"]) == 0
        assert int(testsuite.attrib["skipped"]) == 0

        cases_by_name = {
            case.attrib["name"]: case for case in testsuite.findall("testcase")
        }
        assert set(cases_by_name) == set(emitted_defs)

        expected_targets = {test.name: test.target for test in suite.tests}
        assert expected_targets["test_compute_total"] == "compute_total"
        assert expected_targets["test_widget_reset"] == "widget_reset"
        assert expected_targets["test_widget_instantiation"] == "Widget"
        assert any(t == "Widget.reset" for t in expected_targets.values())
        assert any(t == "Widget.render" for t in expected_targets.values())

        for test in suite.tests:
            failure = cases_by_name[test.name].find("failure")
            assert failure is not None, f"Missing failure record for {test.name}"
            failure_text = f"{failure.attrib.get('message', '')}\n{failure.text or ''}"
            assert "Unimplemented test scaffold" in failure_text
            assert test.target in failure_text
            if test.name == "test_widget_instantiation":
                assert "instantiation" in failure_text


# ── PRBuilder ────────────────────────────────────────────────────


class TestPRBuilder:
    """Test suite for PRBuilder."""

    def test_create(self) -> None:
        builder = PRBuilder()
        pr = builder.create([FileChange("a.py", "code")])
        assert pr.branch.startswith("auto/")
        assert pr.file_count == 1

    def test_auto_title(self) -> None:
        builder = PRBuilder()
        pr = builder.create([FileChange("new.py", "x", "add")])
        assert "new.py" in pr.title


# ── ReviewLoop ───────────────────────────────────────────────────


class TestReviewLoop:
    """Test suite for ReviewLoop."""

    def test_does_not_converge_from_unexecuted_scaffolds(self) -> None:
        loop = ReviewLoop(max_iterations=5, approval_threshold=0.7)
        result = loop.run("Create a module with add and subtract")
        assert not result.converged
        assert result.final_code is not None
        assert result.final_tests is not None
        assert result.final_tests.test_count >= 2
        # Deterministic generator produces identical artifacts, so no pointless retries
        assert result.iterations == 1
        assert len(result.reviews) == 1
        review = result.reviews[0]
        assert not review.approved
        assert any("not executed" in issue.lower() for issue in review.issues)

    def test_low_threshold_still_cannot_approve_scaffolds(self) -> None:
        loop = ReviewLoop(max_iterations=3, approval_threshold=0.1)
        result = loop.run("Create a module with add and subtract")
        assert not result.converged
        assert result.iterations == 1
        assert all(not r.approved for r in result.reviews)
        assert result.reviews[0].score <= 0.7

    def test_scaffold_count_does_not_inflate_review_score(self) -> None:
        loop = ReviewLoop(max_iterations=1, approval_threshold=0.7)
        bundle = CodeGenerator().generate("Create a module with add and subtract")
        populated = TestGenerator().from_source(bundle.source)
        empty = TestSuite(module_name="empty")
        assert populated.test_count > 0

        review_with_scaffolds = loop._review(bundle, populated, iteration=1)
        review_without_scaffolds = loop._review(bundle, empty, iteration=1)
        assert review_with_scaffolds.score == review_without_scaffolds.score
        assert not review_with_scaffolds.approved
        assert not review_without_scaffolds.approved

    def test_has_reviews(self) -> None:
        loop = ReviewLoop(max_iterations=3)
        result = loop.run("Build something")
        assert len(result.reviews) == 1
        assert not result.converged
        assert not result.reviews[0].approved

    def test_result_to_dict(self) -> None:
        loop = ReviewLoop()
        result = loop.run("Create a tool with process")
        d = result.to_dict()
        assert d["converged"] is False
        assert d["iterations"] == 1
        assert d["tests"] >= 1
