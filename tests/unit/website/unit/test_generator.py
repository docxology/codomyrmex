"""
Unit tests for the WebsiteGenerator class — Zero-Mock compliant.

Tests use real Jinja2 templates and a real DataProvider against
temporary project structures. No unittest.mock is used.
"""

from os.path import relpath

import pytest
from jinja2 import FileSystemLoader, TemplateNotFound, UndefinedError

from codomyrmex.website.generator import WebsiteGenerator

# ── Fixtures ────────────────────────────────────────────────────────


@pytest.fixture
def minimal_project(tmp_path):
    """Create a minimal project tree that DataProvider can scan."""
    src = tmp_path / "src" / "codomyrmex"
    src.mkdir(parents=True)
    (tmp_path / "scripts").mkdir()
    (tmp_path / ".github" / "workflows").mkdir(parents=True)
    return tmp_path


@pytest.fixture
def simple_template_dir(tmp_path):
    """Create a tiny Jinja2 template set for fast test generation."""
    tpl = tmp_path / "tpl"
    tpl.mkdir()
    # base.html — minimal layout
    (tpl / "base.html").write_text(
        "<!DOCTYPE html><html><body>{% block content %}{% endblock %}</body></html>"
    )
    # index.html — inherits base
    (tpl / "index.html").write_text(
        '{% extends "base.html" %}{% block content %}'
        "<h1>{{ system.status }}</h1>"
        "{% endblock %}"
    )
    return tpl


# ── Init Tests ──────────────────────────────────────────────────────


@pytest.mark.unit
class TestWebsiteGeneratorInit:
    """Tests for WebsiteGenerator initialization."""

    def test_init_with_output_dir(self, tmp_path):
        """Test initialization with just output_dir."""
        output_dir = tmp_path / "output"
        gen = WebsiteGenerator(output_dir=str(output_dir))

        assert gen.output_dir == output_dir
        assert gen.data_provider is not None

    def test_init_with_root_dir(self, tmp_path):
        """Test initialization with explicit root_dir."""
        output_dir = tmp_path / "output"
        root = tmp_path / "root"
        root.mkdir()

        gen = WebsiteGenerator(output_dir=str(output_dir), root_dir=str(root))

        assert gen.output_dir == output_dir
        assert gen.root_dir == root

    def test_init_creates_data_provider(self, tmp_path):
        """Test that DataProvider is created during init."""
        gen = WebsiteGenerator(output_dir=str(tmp_path / "output"))
        assert gen.data_provider is not None


# ── Generate Tests ──────────────────────────────────────────────────


@pytest.mark.unit
class TestWebsiteGeneratorGenerate:
    """Tests for the generate() method using real templates."""

    def test_generate_creates_output_directory(self, minimal_project):
        """Test that generate creates the output directory."""
        output_dir = minimal_project / "website_output"
        gen = WebsiteGenerator(
            output_dir=str(output_dir),
            root_dir=str(minimal_project),
        )
        gen.generate()

        assert output_dir.exists()
        assert (output_dir / "index.html").exists()

    def test_generate_replaces_dedicated_relative_output(
        self, minimal_project, simple_template_dir
    ):
        """Replace stale site files without touching adjacent files."""
        output_dir = minimal_project / "website_output"
        output_dir.mkdir()
        (output_dir / "old_file.txt").write_text("old content")
        marker = minimal_project / "unrelated.txt"
        marker.write_text("keep me")

        gen = WebsiteGenerator(
            output_dir=relpath(output_dir),
            root_dir=str(minimal_project),
        )
        gen.env.loader = FileSystemLoader(simple_template_dir)

        assert gen.generate() is None
        assert not (output_dir / "old_file.txt").exists()
        assert "<h1>" in (output_dir / "index.html").read_text()
        assert marker.read_text() == "keep me"

    def test_generate_produces_all_pages(self, minimal_project):
        """Test that all 10 pages are generated."""
        output_dir = minimal_project / "website_output"
        gen = WebsiteGenerator(
            output_dir=str(output_dir),
            root_dir=str(minimal_project),
        )
        gen.generate()

        expected_pages = [
            "index.html",
            "health.html",
            "modules.html",
            "scripts.html",
            "chat.html",
            "agents.html",
            "config.html",
            "docs.html",
            "pipelines.html",
            "awareness.html",
        ]
        for page in expected_pages:
            assert (output_dir / page).exists(), f"Missing page: {page}"


# ── _render_page Tests ──────────────────────────────────────────────


@pytest.mark.unit
class TestWebsiteGeneratorRenderPage:
    """Tests for _render_page() with real Jinja2 templates."""

    def test_render_page_creates_html_file(self, tmp_path, simple_template_dir):
        """Test that _render_page creates the correct HTML file."""
        output_dir = tmp_path / "output"
        output_dir.mkdir()

        gen = WebsiteGenerator(output_dir=str(output_dir))
        # Override templates dir to use our simple templates
        gen.templates_dir = simple_template_dir
        from jinja2 import Environment, select_autoescape

        gen.env = Environment(
            loader=FileSystemLoader(simple_template_dir),
            autoescape=select_autoescape(["html", "xml"]),
        )

        gen._render_page("index.html", {"system": {"status": "Operational"}})

        result = (output_dir / "index.html").read_text()
        assert "<h1>Operational</h1>" in result

    def test_render_page_passes_context_correctly(self, tmp_path, simple_template_dir):
        """Test that context variables appear in rendered output."""
        output_dir = tmp_path / "output"
        output_dir.mkdir()

        gen = WebsiteGenerator(output_dir=str(output_dir))
        from jinja2 import Environment, select_autoescape

        gen.env = Environment(
            loader=FileSystemLoader(simple_template_dir),
            autoescape=select_autoescape(["html", "xml"]),
        )

        gen._render_page("index.html", {"system": {"status": "Degraded"}})

        result = (output_dir / "index.html").read_text()
        assert "Degraded" in result


# ── _copy_assets Tests ──────────────────────────────────────────────


@pytest.mark.unit
class TestWebsiteGeneratorCopyAssets:
    """Tests for _copy_assets() with real file structures."""

    def test_copy_assets_copies_directory(self, tmp_path):
        """Test that _copy_assets copies the assets directory."""
        output_dir = tmp_path / "output"
        output_dir.mkdir()

        # Create real assets directory
        assets_dir = tmp_path / "assets"
        assets_dir.mkdir()
        (assets_dir / "css").mkdir()
        (assets_dir / "css" / "style.css").write_text("body { color: red; }")
        (assets_dir / "js").mkdir()
        (assets_dir / "js" / "app.js").write_text("console.log('hello');")

        gen = WebsiteGenerator(output_dir=str(output_dir))
        gen.assets_dir = assets_dir

        gen._copy_assets()

        assert (output_dir / "assets" / "css" / "style.css").exists()
        assert (output_dir / "assets" / "js" / "app.js").exists()
        assert (
            output_dir / "assets" / "css" / "style.css"
        ).read_text() == "body { color: red; }"

    def test_copy_assets_handles_missing_assets_dir(self, tmp_path):
        """Test that _copy_assets handles missing assets directory gracefully."""
        output_dir = tmp_path / "output"
        output_dir.mkdir()

        gen = WebsiteGenerator(output_dir=str(output_dir))
        gen.assets_dir = tmp_path / "nonexistent_assets"

        # Should not raise an exception
        gen._copy_assets()

        assert not (output_dir / "assets").exists()


# ── Integration Tests ───────────────────────────────────────────────


@pytest.mark.unit
class TestWebsiteGeneratorIntegration:
    """Full generation workflow with real templates and DataProvider."""

    def test_full_generation_workflow(self, minimal_project):
        """Test the complete website generation with real project."""
        output_dir = minimal_project / "website_output"

        gen = WebsiteGenerator(
            output_dir=str(output_dir),
            root_dir=str(minimal_project),
        )
        gen.generate()

        assert output_dir.exists()
        assert (output_dir / "index.html").exists()
        assert (output_dir / "scripts.html").exists()
        assert (output_dir / "assets").exists()

        # Verify generated HTML has content
        index_html = (output_dir / "index.html").read_text()
        assert len(index_html) > 100
        assert "<html" in index_html.lower()

    def test_regeneration_is_idempotent(self, minimal_project):
        """Test that running generate twice produces same output."""
        output_dir = minimal_project / "website_output"
        gen = WebsiteGenerator(
            output_dir=str(output_dir),
            root_dir=str(minimal_project),
        )

        gen.generate()
        first_index = (output_dir / "index.html").read_text()

        gen.generate()
        second_index = (output_dir / "index.html").read_text()

        assert first_index == second_index


# ── Error Handling Tests ────────────────────────────────────────────


@pytest.mark.unit
class TestGeneratorErrorHandling:
    """Tests for template failures and preservation of the published site."""

    @pytest.mark.parametrize(
        "template",
        [None, "{{ undefined_var.method() }}"],
        ids=["missing", "broken"],
    )
    def test_optional_template_is_skipped(
        self, minimal_project, simple_template_dir, template
    ):
        output_dir = minimal_project / "output"
        if template is not None:
            (simple_template_dir / "health.html").write_text(template)
        (simple_template_dir / "modules.html").write_text("<h1>Modules</h1>")
        gen = WebsiteGenerator(str(output_dir), root_dir=str(minimal_project))
        gen.env.loader = FileSystemLoader(simple_template_dir)

        gen.generate()

        assert not (output_dir / "health.html").exists()
        assert "<h1>" in (output_dir / "index.html").read_text()
        assert (output_dir / "modules.html").read_text() == "<h1>Modules</h1>"

    @pytest.mark.parametrize(
        ("template", "error", "message"),
        [
            (None, TemplateNotFound, r"index\.html"),
            ("{{ undefined_var.method() }}", UndefinedError, "undefined_var"),
            ("", ValueError, r"index\.html"),
            (" \n ", ValueError, r"index\.html"),
        ],
        ids=["missing", "broken", "empty", "blank"],
    )
    def test_required_index_failure_keeps_published_site(
        self, minimal_project, simple_template_dir, capsys, template, error, message
    ):
        output_dir = minimal_project / "output"
        output_dir.mkdir()
        published = "<h1>Previously published site</h1>"
        (output_dir / "index.html").write_text(published)
        marker = output_dir / "published.txt"
        marker.write_text("previous generation")
        index_template = simple_template_dir / "index.html"
        if template is None:
            index_template.unlink()
        else:
            index_template.write_text(template)
        gen = WebsiteGenerator(str(output_dir), root_dir=str(minimal_project))
        gen.env.loader = FileSystemLoader(simple_template_dir)
        before = set(minimal_project.iterdir())

        with pytest.raises(error, match=message):
            gen.generate()

        assert (output_dir / "index.html").read_text() == published
        assert marker.read_text() == "previous generation"
        assert set(minimal_project.iterdir()) == before
        assert "Website generation complete." not in capsys.readouterr().out

    def test_missing_index_does_not_publish_new_site(
        self, minimal_project, simple_template_dir
    ):
        output_dir = minimal_project / "output"
        (simple_template_dir / "index.html").unlink()
        gen = WebsiteGenerator(str(output_dir), root_dir=str(minimal_project))
        gen.env.loader = FileSystemLoader(simple_template_dir)

        with pytest.raises(TemplateNotFound, match=r"index\.html"):
            gen.generate()

        assert not output_dir.exists()

    def test_asset_copy_failure_keeps_published_site(
        self, minimal_project, simple_template_dir
    ):
        output_dir = minimal_project / "output"
        output_dir.mkdir()
        published = "<h1>Previously published site</h1>"
        (output_dir / "index.html").write_text(published)
        bad_assets = minimal_project / "not-a-directory"
        bad_assets.write_text("cannot be copied as a directory")
        gen = WebsiteGenerator(str(output_dir), root_dir=str(minimal_project))
        gen.env.loader = FileSystemLoader(simple_template_dir)
        gen.assets_dir = bad_assets

        with pytest.raises(NotADirectoryError):
            gen.generate()

        assert (output_dir / "index.html").read_text() == published

    def test_symlink_output_does_not_replace_target(
        self, minimal_project, simple_template_dir
    ):
        target = minimal_project / "existing_directory"
        target.mkdir()
        marker = target / "unrelated.txt"
        marker.write_text("keep me")
        output_dir = minimal_project / "output"
        output_dir.symlink_to(target, target_is_directory=True)
        gen = WebsiteGenerator(str(output_dir), root_dir=str(minimal_project))
        gen.env.loader = FileSystemLoader(simple_template_dir)

        with pytest.raises(ValueError, match="symlink"):
            gen.generate()

        assert output_dir.is_symlink()
        assert marker.read_text() == "keep me"

    def test_project_root_cannot_be_replaced(self, minimal_project):
        marker = minimal_project / "unrelated.txt"
        marker.write_text("keep me")
        gen = WebsiteGenerator(str(minimal_project), root_dir=str(minimal_project))

        with pytest.raises(ValueError, match="Website output cannot contain"):
            gen.generate()

        assert marker.read_text() == "keep me"
