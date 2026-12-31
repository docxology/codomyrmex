"""Tests for ExamplesValidator and related dataclasses.

No mocks. Tests real dataclass behavior, enum values,
and ExamplesValidator initialization.
"""

import json
import subprocess
import sys
from pathlib import Path

import pytest

from codomyrmex.validation.examples_validator import (
    ExamplesValidator,
    ModuleValidationResult,
    ValidationIssue,
    ValidationSeverity,
    ValidationType,
)


@pytest.mark.unit
class TestValidationSeverity:
    """Tests for ValidationSeverity enum values."""

    def test_critical_value(self):
        assert ValidationSeverity.CRITICAL.value == "critical"

    def test_error_value(self):
        assert ValidationSeverity.ERROR.value == "error"

    def test_warning_value(self):
        assert ValidationSeverity.WARNING.value == "warning"

    def test_info_value(self):
        assert ValidationSeverity.INFO.value == "info"

    def test_member_count(self):
        assert len(list(ValidationSeverity)) == 4

    def test_is_string_enum(self):
        assert isinstance(ValidationSeverity.CRITICAL, str)
        assert ValidationSeverity.CRITICAL == "critical"


@pytest.mark.unit
class TestValidationType:
    """Tests for ValidationType enum values."""

    def test_execution_value(self):
        assert ValidationType.EXECUTION.value == "execution"

    def test_configuration_value(self):
        assert ValidationType.CONFIGURATION.value == "configuration"

    def test_documentation_value(self):
        assert ValidationType.DOCUMENTATION.value == "documentation"

    def test_test_references_value(self):
        assert ValidationType.TEST_REFERENCES.value == "test_references"

    def test_output_files_value(self):
        assert ValidationType.OUTPUT_FILES.value == "output_files"

    def test_member_count(self):
        assert len(list(ValidationType)) == 5


@pytest.mark.unit
class TestValidationIssue:
    """Tests for ValidationIssue dataclass."""

    def test_create_with_required_fields(self):
        issue = ValidationIssue(
            module="test_module",
            validation_type=ValidationType.EXECUTION,
            severity=ValidationSeverity.ERROR,
            message="Test failed",
        )
        assert issue.module == "test_module"
        assert issue.validation_type == ValidationType.EXECUTION
        assert issue.severity == ValidationSeverity.ERROR
        assert issue.message == "Test failed"

    def test_optional_fields_default_to_none(self):
        issue = ValidationIssue(
            module="m",
            validation_type=ValidationType.CONFIGURATION,
            severity=ValidationSeverity.INFO,
            message="msg",
        )
        assert issue.details is None
        assert issue.file_path is None
        assert issue.line_number is None

    def test_create_with_all_fields(self):
        issue = ValidationIssue(
            module="mymodule",
            validation_type=ValidationType.DOCUMENTATION,
            severity=ValidationSeverity.WARNING,
            message="Missing docstring",
            details="Function foo has no docstring",
            file_path="/src/mymodule/foo.py",
            line_number=42,
        )
        assert issue.line_number == 42
        assert issue.file_path == "/src/mymodule/foo.py"
        assert issue.details == "Function foo has no docstring"


@pytest.mark.unit
class TestModuleValidationResult:
    """Tests for ModuleValidationResult dataclass."""

    def test_successful_result(self):
        result = ModuleValidationResult(module="mymodule", success=True)
        assert result.success is True
        assert result.issues == []
        assert result.metadata == {}
        assert result.duration == 0.0

    def test_failed_result_with_issues(self):
        issue = ValidationIssue(
            module="mymodule",
            validation_type=ValidationType.EXECUTION,
            severity=ValidationSeverity.CRITICAL,
            message="Import failed",
        )
        result = ModuleValidationResult(
            module="mymodule",
            success=False,
            issues=[issue],
            duration=1.5,
        )
        assert result.success is False
        assert len(result.issues) == 1
        assert result.duration == 1.5

    def test_result_with_metadata(self):
        result = ModuleValidationResult(
            module="test_mod",
            success=True,
            metadata={"version": "1.0", "tests_run": 5},
        )
        assert result.metadata["version"] == "1.0"
        assert result.metadata["tests_run"] == 5

    def test_multiple_issues(self):
        issues = [
            ValidationIssue(
                module="mod",
                validation_type=ValidationType.EXECUTION,
                severity=ValidationSeverity.ERROR,
                message=f"Error {i}",
            )
            for i in range(3)
        ]
        result = ModuleValidationResult(module="mod", success=False, issues=issues)
        assert len(result.issues) == 3


@pytest.mark.unit
class TestExamplesValidatorInit:
    """Tests for ExamplesValidator initialization."""

    def test_init_with_required_args(self, tmp_path):
        output_dir = tmp_path / "output"
        validator = ExamplesValidator(
            root_dir=tmp_path,
            output_dir=output_dir,
        )
        assert validator.root_dir == tmp_path
        assert validator.output_dir == output_dir

    def test_default_parallel_jobs(self, tmp_path):
        validator = ExamplesValidator(
            root_dir=tmp_path,
            output_dir=tmp_path / "out",
        )
        assert validator.parallel_jobs == 4

    def test_custom_parallel_jobs(self, tmp_path):
        validator = ExamplesValidator(
            root_dir=tmp_path,
            output_dir=tmp_path / "out",
            parallel_jobs=2,
        )
        assert validator.parallel_jobs == 2

    def test_init_accepts_path_objects(self, tmp_path):
        root = tmp_path / "root"
        root.mkdir()
        out = tmp_path / "out"
        validator = ExamplesValidator(root_dir=root, output_dir=out)
        assert validator.root_dir == root
        assert validator.output_dir == out


@pytest.mark.unit
class TestExamplesValidatorSelection:
    def run_cli(self, root, monkeypatch, *options):
        source = Path(__file__).resolve().parents[3] / "src"
        monkeypatch.setenv("PYTHONPATH", str(source))
        (root / "src").mkdir(exist_ok=True)
        for name in ("one", "two", "other"):
            module = root / "scripts" / name
            module.mkdir(parents=True, exist_ok=True)
            (module / "example.py").write_text("value = 1\n")
        return subprocess.run(
            [
                sys.executable,
                str(source / "codomyrmex/validation/examples_validator.py"),
                "--types",
                "documentation",
                *options,
            ],
            cwd=root,
            text=True,
            capture_output=True,
            timeout=30,
            check=False,
        )

    def test_repeated_modules_select_only_named_examples(self, tmp_path, monkeypatch):
        result = self.run_cli(tmp_path, monkeypatch, "-m", "one", "--modules", "two")
        assert result.returncode == 0, result.stderr
        (report,) = (tmp_path / "output/validation_reports").glob("*.json")
        data = json.loads(report.read_text())
        assert set(data["modules"]) == {"one", "two"}
        assert data["summary"]["total_modules"] == 2
        assert {issue["module"] for issue in data["issues"]} == {"one", "two"}

    @pytest.mark.parametrize("options", [("-m", "one", "-m", "absent"), ("--fix",)])
    def test_invalid_requests_fail_before_reporting(
        self, tmp_path, monkeypatch, options
    ):
        result = self.run_cli(tmp_path, monkeypatch, *options)
        assert result.returncode == 2
        assert options[-1] in result.stderr
        assert not (tmp_path / "output").exists()

    def test_api_rejects_unsupported_fix(self, tmp_path):
        validator = ExamplesValidator(tmp_path, tmp_path / "out")
        with pytest.raises(NotImplementedError, match="fix"):
            validator.validate_all([ValidationType.DOCUMENTATION], fix=True)

    def test_failed_validation_and_retry_keep_both_reports(self, tmp_path, monkeypatch):
        source = tmp_path / "scripts/one/settings.yaml"
        source.parent.mkdir(parents=True)
        source.write_text("broken: [\n")
        options = ("-m", "one", "--types", "configuration")
        failed = self.run_cli(tmp_path, monkeypatch, *options)
        assert failed.returncode == 1, failed.stderr
        reports = tmp_path / "output/validation_reports"
        (original,) = reports.glob("validation_report_*.json")
        before = original.read_bytes()
        assert json.loads(before)["summary"]["severity_breakdown"]["error"] == 1
        source.write_text("valid: true\n")
        repaired = self.run_cli(tmp_path, monkeypatch, *options)
        assert repaired.returncode == 0, repaired.stderr
        assert original.read_bytes() == before
        assert len(list(reports.glob("validation_report_*.json"))) == 2
