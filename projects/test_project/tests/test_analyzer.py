"""Tests for the analyzer module."""

from pathlib import Path

from src.analyzer import AnalysisResult, ProjectAnalyzer


class TestAnalysisResult:
    """Tests for the AnalysisResult dataclass."""

    def test_creation(self):
        """Test AnalysisResult creation."""
        result = AnalysisResult(file_path=Path("test.py"))

        assert result.file_path == Path("test.py")
        assert result.metrics == {}
        assert result.issues == []
        assert result.patterns == []

    def test_has_issues_empty(self):
        """Test has_issues returns False when no issues."""
        result = AnalysisResult(file_path=Path("test.py"))
        assert result.has_issues is False

    def test_has_issues_with_issues(self):
        """Test has_issues returns True when issues exist."""
        result = AnalysisResult(
            file_path=Path("test.py"), issues=[{"type": "warning", "message": "test"}]
        )
        assert result.has_issues is True

    def test_to_dict(self):
        """Test dictionary conversion."""
        result = AnalysisResult(
            file_path=Path("test.py"),
            metrics={"lines_of_code": 100},
            patterns=["type_hints"],
        )

        d = result.to_dict()

        assert d["file"] == "test.py"
        assert d["metrics"]["lines_of_code"] == 100
        assert "type_hints" in d["patterns"]


class TestProjectAnalyzer:
    """Tests for the ProjectAnalyzer class."""

    def test_initialization(self):
        """Test analyzer initialization."""
        analyzer = ProjectAnalyzer()

        assert analyzer.include_patterns == ["*.py"]
        assert len(analyzer.exclude_patterns) > 0
        assert analyzer.max_complexity == 10

    def test_analyze_file(self, sample_python_file: Path):
        """Test single file analysis."""
        analyzer = ProjectAnalyzer()
        results = analyzer.analyze(sample_python_file)

        assert "files" in results
        assert len(results["files"]) == 1

        file_result = results["files"][0]
        assert file_result["metrics"]["lines_of_code"] > 0
        assert file_result["metrics"]["functions"] >= 2  # async_function, sync_function
        assert file_result["metrics"]["classes"] >= 1  # SampleClass

    def test_analyze_directory(self, sample_directory: Path):
        """Test directory analysis."""
        analyzer = ProjectAnalyzer()
        results = analyzer.analyze(sample_directory)

        assert "files" in results
        assert "summary" in results
        assert results["summary"]["total_files"] >= 2  # At least main.py and utils.py

    def test_analyze_nonexistent_path(self):
        """Test analysis of nonexistent path."""
        analyzer = ProjectAnalyzer()
        results = analyzer.analyze(Path("/nonexistent/path"))

        assert "error" in results
        assert results["files"] == []

    def test_pattern_detection(self, sample_python_file: Path):
        """Test code pattern detection."""
        analyzer = ProjectAnalyzer()
        results = analyzer.analyze(sample_python_file)

        file_result = results["files"][0]
        patterns = file_result["patterns"]

        # Our sample file has async functions, dataclasses, type hints
        assert "async_functions" in patterns
        assert "dataclasses" in patterns
        assert "type_hints" in patterns

    def test_issue_detection(self, tmp_path: Path):
        """Exercise both quality and complexity analysis on a local source file."""
        source = tmp_path / "branches.py"
        source.write_text(
            "def classify(value):\n"
            + "".join(f"    if value == {i}: return {i}\n" for i in range(11))
            + "    return undefined_label\n"
        )
        issues = ProjectAnalyzer().analyze(source)["files"][0]["issues"]
        assert any(
            issue["type"] == "pylint" and "undefined_label" in issue["message"]
            for issue in issues
        )
        assert any(
            issue["type"] == "complexity" and issue["line"] == 1 for issue in issues
        )

    def test_default_exclusions(self):
        analyzer = ProjectAnalyzer()
        for item in [
            "test_example.py",
            "tests/test_example.py",
            "src/__pycache__/x.py",
            ".git/hooks/tool.py",
            "src/venv/lib/site.py",
        ]:
            assert analyzer._should_exclude(Path(item)), item
        for item in [
            "test_project/src/main.py",
            "src/latest_example.py",
            "env/main.py",
        ]:
            assert not analyzer._should_exclude(Path(item)), item

    def test_configured_directory_globs(self, tmp_path: Path):
        settings = tmp_path / "settings.yaml"
        settings.write_text(
            "analysis:\n  exclude_patterns:\n"
            "    - '**/generated-*/**'\n"
            "    - '**/vendor/*/build/**'\n"
        )
        analyzer = ProjectAnalyzer(config_path=settings)
        assert analyzer._should_exclude(Path("generated-docs/example.py"))
        assert analyzer._should_exclude(Path("src/vendor/lib/build/bin/example.py"))
        assert not analyzer._should_exclude(Path("src/vendor/lib/source/example.py"))
        assert not analyzer._should_exclude(Path("src/generated-example.py"))

    def test_summary_generation(self, sample_directory: Path):
        """Test summary statistics generation."""
        analyzer = ProjectAnalyzer()
        results = analyzer.analyze(sample_directory)

        summary = results["summary"]

        assert "total_files" in summary
        assert "total_lines" in summary
        assert "total_functions" in summary
        assert "total_classes" in summary
        assert "patterns_found" in summary

        # Verify calculations are sensible
        assert summary["total_files"] > 0
        assert summary["total_lines"] > 0
