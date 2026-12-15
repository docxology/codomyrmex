"""Static site generator for the Codomyrmex website.

Provides WebsiteGenerator, which renders Jinja2 HTML templates with
data from DataProvider and copies static assets to produce a complete
static website.
"""

import shutil
from pathlib import Path
from tempfile import TemporaryDirectory, mkdtemp

from jinja2 import Environment, FileSystemLoader, select_autoescape

from codomyrmex.logging_monitoring import get_logger

from .data_provider import DataProvider

logger = get_logger(__name__)


class WebsiteGenerator:
    """
    Generates the static website.
    """

    def __init__(self, output_dir: str, root_dir: str | None = None):

        self.output_dir = Path(output_dir)
        # Assuming we are running from project root, or passing it in.
        # Default to finding the project root relative to this file if not provided.
        if root_dir:
            self.root_dir = Path(root_dir)
        else:
            # src/codomyrmex/website/generator.py -> .../src/codomyrmex/website -> .../src/codomyrmex -> .../src -> .../root
            self.root_dir = Path(__file__).resolve().parent.parent.parent.parent

        self.module_dir = Path(__file__).resolve().parent
        self.templates_dir = self.module_dir / "templates"
        self.assets_dir = self.module_dir / "assets"

        self.data_provider = DataProvider(self.root_dir, start_push=False)

        self.env = Environment(
            loader=FileSystemLoader(self.templates_dir),
            autoescape=select_autoescape(["html", "xml"]),
        )

    def generate(self) -> None:
        """Render a complete site before replacing the dedicated output directory."""
        print(f"Generating website to {self.output_dir}...")
        output_dir = self._checked_output_dir()

        context = {
            "system": self.data_provider.get_system_summary(),
            "modules": self.data_provider.get_modules(),
            "agents": self.data_provider.get_actual_agents(),
            "scripts": self.data_provider.get_available_scripts(),
            "config_files": self.data_provider.get_config_files(),
            "doc_tree": self.data_provider.get_doc_tree(),
            "pipelines": self.data_provider.get_pipeline_status(),
            # Do not bake process uptime into static HTML. The live API and
            # browser refresh provide runtime health when a server is running.
            "health": self.data_provider.get_health_status(include_runtime=False),
            "awareness": self.data_provider.get_pai_awareness_data(),
        }

        pages = (
            "health.html",
            "modules.html",
            "tools.html",
            "scripts.html",
            "chat.html",
            "agents.html",
            "config.html",
            "docs.html",
            "pipelines.html",
            "awareness.html",
            "pai_control.html",
            "dispatch.html",
            "telemetry.html",
        )
        output_dir.parent.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(
            prefix=".website-build-", dir=output_dir.parent
        ) as work:
            staging_dir = Path(work) / "site"
            staging_dir.mkdir()
            self._render_page(
                "index.html", context, output_dir=staging_dir, require_content=True
            )
            for page in pages:
                try:
                    self._render_page(page, context, output_dir=staging_dir)
                except Exception as exc:
                    logger.warning("Skipping %s: %s", page, exc)

            self._copy_assets(output_dir=staging_dir)
            self._publish_site(staging_dir, output_dir)

        print("Website generation complete.")

    def _checked_output_dir(self) -> Path:
        if self.output_dir.is_symlink():
            raise ValueError(f"Website output cannot be a symlink: {self.output_dir}")
        output_dir = self.output_dir.resolve()
        if output_dir.exists() and not output_dir.is_dir():
            raise NotADirectoryError(f"Website output is not a directory: {output_dir}")
        project_inputs = (
            self.module_dir,
            self.templates_dir,
            self.assets_dir,
            *(
                self.root_dir / name
                for name in (
                    ".git",
                    ".github",
                    "config",
                    "docs",
                    "scripts",
                    "src",
                    "tests",
                )
            ),
        )
        for path in (self.root_dir.resolve(), Path.cwd()):
            if path.is_relative_to(output_dir):
                raise ValueError(f"Website output cannot contain {path}: {output_dir}")
        for path in map(Path.resolve, project_inputs):
            if path.is_relative_to(output_dir) or output_dir.is_relative_to(path):
                raise ValueError(f"Website output overlaps {path}: {output_dir}")
        return output_dir

    @staticmethod
    def _publish_site(staging_dir: Path, output_dir: Path) -> None:
        if not output_dir.exists():
            staging_dir.rename(output_dir)
            return

        backup_dir = Path(mkdtemp(prefix=".website-backup-", dir=output_dir.parent))
        previous_site = backup_dir / "site"
        try:
            output_dir.rename(previous_site)
            try:
                staging_dir.rename(output_dir)
            except BaseException:
                previous_site.rename(output_dir)
                raise
        except BaseException:
            if previous_site.exists():
                logger.error(
                    "Could not restore the previous site; kept at %s", previous_site
                )
            else:
                backup_dir.rmdir()
            raise

        try:
            shutil.rmtree(backup_dir)
        except OSError as exc:
            logger.warning(
                "Could not remove the previous site at %s: %s", backup_dir, exc
            )

    def _render_page(
        self,
        template_name: str,
        context: dict,
        *,
        output_dir: Path | None = None,
        require_content: bool = False,
    ) -> None:
        """Render a Jinja2 template with the given context and write to output.

        Loads *template_name* from the templates directory, renders it with
        *context*, and writes the resulting HTML to the output directory.
        """
        template = self.env.get_template(template_name)
        output = template.render(**context)
        if require_content and (not output or output.isspace()):
            raise ValueError(f"Required website page is empty: {template_name}")
        destination = self.output_dir if output_dir is None else output_dir
        (destination / template_name).write_text(output, encoding="utf-8")
        print(f"Rendered {template_name}")

    def _copy_assets(self, *, output_dir: Path | None = None) -> None:
        """Copy static assets (CSS, JS) to the output directory."""
        if self.assets_dir.exists():
            destination = self.output_dir if output_dir is None else output_dir
            shutil.copytree(self.assets_dir, destination / "assets")
            print("Copied assets")
