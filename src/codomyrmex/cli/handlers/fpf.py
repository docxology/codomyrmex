import json
from pathlib import Path

from codomyrmex.cli.utils import print_error, print_success
from codomyrmex.logging_monitoring import get_logger

logger = get_logger(__name__)


def handle_fpf_fetch(repo: str, branch: str, output: str | None) -> bool:
    """Handle FPF fetch command."""
    try:
        from codomyrmex.fpf import FPFFetcher

        fetcher = FPFFetcher()

        print(f"Fetching FPF specification from {repo} ({branch})...")
        content = fetcher.fetch_latest(repo, branch)

        if output:
            Path(output).write_text(content, encoding="utf-8")
            print_success(f"FPF specification fetched and saved to {output}")
        else:
            print(content)

        return True
    except Exception as e:
        logger.error("Error fetching FPF specification: %s", e, exc_info=True)
        print_error(f"Error fetching FPF specification: {e!s}")
        return False


def handle_fpf_parse(file: str, output: str | None) -> bool:
    """Handle FPF parse command."""
    try:
        from codomyrmex.fpf import FPFClient

        client = FPFClient()
        spec = client.load_from_file(file)

        print_success(
            f"Parsed FPF specification: {len(spec.patterns)} patterns, {len(spec.concepts)} concepts"
        )

        if output:
            client.export_json(output)
            print_success(f"Exported to {output}")

        return True
    except Exception as e:
        logger.error("Error parsing FPF specification: %s", e, exc_info=True)
        print_error(f"Error parsing FPF specification: {e!s}")
        return False


def handle_fpf_export(file: str, output: str, format: str) -> bool:
    """Handle FPF export command."""
    try:
        from codomyrmex.fpf import FPFClient

        client = FPFClient()
        client.load_from_file(file)
        client.export_json(output)

        print_success(f"Exported FPF specification to {output}")
        return True
    except Exception as e:
        logger.error("Error exporting FPF specification: %s", e, exc_info=True)
        print_error(f"Error exporting FPF specification: {e!s}")
        return False


def handle_fpf_search(query: str, file: str | None, filters: dict) -> bool:
    """Handle FPF search command."""
    try:
        if not file:
            # Try default location
            default_path = Path(__file__).parent.parent.parent / "fpf" / "FPF-Spec.md"
            if default_path.exists():
                file = str(default_path)
            else:
                print_error("No file specified and default not found")
                return False

        from codomyrmex.fpf import FPFClient

        client = FPFClient()
        client.load_from_file(file)
        results = client.search(query, filters)

        print(f"Found {len(results)} matching patterns:")
        for pattern in results:
            print(f"  - {pattern.id}: {pattern.title}")

        return True
    except Exception as e:
        logger.error("Error searching FPF: %s", e, exc_info=True)
        print_error(f"Error searching FPF: {e!s}")
        return False


def handle_fpf_visualize(
    file: str, viz_type: str, output: str, format: str, layout: str, chart_type: str
) -> bool:
    """Handle FPF visualize command."""
    try:
        from codomyrmex.fpf import FPFClient, FPFVisualizer

        client = FPFClient()
        client.load_from_file(file)

        print(f"Generating {viz_type} visualization ({format})...")
        if format == "png":
            # PNG rendering needs matplotlib/networkx; import only on this path.
            from codomyrmex.fpf.visualization.visualizer_png import FPFVisualizerPNG

            png_visualizer = FPFVisualizerPNG()
            output_path = Path(output)

            if viz_type == "shared-terms":
                png_visualizer.visualize_shared_terms_network(client.spec, output_path)
            elif viz_type == "dependencies":
                png_visualizer.visualize_pattern_dependencies(
                    client.spec, output_path, layout=layout
                )
            elif viz_type == "concept-map":
                png_visualizer.visualize_concept_map(
                    client.spec, output_path, layout=layout
                )
            elif viz_type == "part-hierarchy":
                png_visualizer.visualize_part_hierarchy(client.spec, output_path)
            elif viz_type == "status-distribution":
                png_visualizer.visualize_status_distribution(
                    client.spec, output_path, chart_type=chart_type
                )
            else:
                # Default to hierarchy
                png_visualizer.visualize_pattern_dependencies(
                    client.spec, output_path, layout="hierarchical"
                )

            print_success(f"PNG visualization saved to {output}")
        else:
            # Use Mermaid visualizer
            if FPFVisualizer is None:
                raise ImportError("FPFVisualizer is not available")
            visualizer = FPFVisualizer()
            if viz_type == "hierarchy":
                diagram = visualizer.visualize_pattern_hierarchy(client.spec.patterns)
            else:
                diagram = visualizer.visualize_dependencies(client.spec.patterns)

            Path(output).write_text(diagram, encoding="utf-8")
            print_success(f"Mermaid diagram saved to {output}")

        return True
    except Exception as e:
        logger.error("Error generating visualization: %s", e, exc_info=True)
        print_error(f"Error generating visualization: {e!s}")
        return False


def handle_fpf_context(
    file: str, pattern: str | None, output: str | None, depth: int
) -> bool:
    """Handle FPF context command."""
    try:
        from codomyrmex.fpf import FPFClient

        client = FPFClient()
        client.load_from_file(file)

        print(f"Building FPF context (pattern: {pattern or 'all'})...")
        if pattern:
            context = client.build_context(pattern_id=pattern)
        else:
            context = client.build_context()

        if output:
            Path(output).write_text(context, encoding="utf-8")
            print_success(f"Context saved to {output}")
        else:
            print(context)

        return True
    except Exception as e:
        logger.error("Error building context: %s", e, exc_info=True)
        print_error(f"Error building context: {e!s}")
        return False


def handle_fpf_export_section(
    file: str,
    part: str | None,
    pattern: str | None,
    output: str,
    include_dependencies: bool,
) -> bool:
    """Handle FPF export-section command."""
    try:
        from codomyrmex.fpf import FPFClient
        from codomyrmex.fpf.io.section_exporter import SectionExporter
        from codomyrmex.fpf.io.section_manager import SectionManager

        client = FPFClient()
        client.load_from_file(file)

        section_manager = SectionManager(client.spec)
        exporter = SectionExporter(section_manager)

        if part:
            exporter.export_part(part, Path(output))
            print_success(f"Part {part} exported to {output}")
        elif pattern:
            exporter.export_single_pattern(
                pattern, Path(output), include_related=include_dependencies
            )
            print_success(f"Pattern {pattern} exported to {output}")
        else:
            print_error("Must specify either --part or --pattern")
            return False

        return True
    except Exception as e:
        logger.error("Error exporting section: %s", e, exc_info=True)
        print_error(f"Error exporting section: {e!s}")
        return False


def handle_fpf_analyze(file: str, output: str | None) -> bool:
    """Handle FPF analyze command."""
    try:
        from codomyrmex.fpf import FPFClient
        from codomyrmex.fpf.analysis.analyzer import FPFAnalyzer

        client = FPFClient()
        client.load_from_file(file)

        analyzer = FPFAnalyzer(client.spec)
        analysis = analyzer.get_analysis_summary()

        if output:
            with open(output, "w", encoding="utf-8") as f:
                json.dump(analysis, f, indent=2, ensure_ascii=False, default=str)
            print_success(f"Analysis saved to {output}")
        else:
            print(json.dumps(analysis, indent=2, default=str))

        return True
    except Exception as e:
        logger.error("Error analyzing FPF: %s", e, exc_info=True)
        print_error(f"Error analyzing FPF: {e!s}")
        return False


def handle_fpf_report(file: str, output: str, include_analysis: bool) -> bool:
    """Handle FPF report command."""
    try:
        from codomyrmex.fpf import FPFClient
        from codomyrmex.fpf.analysis.report_generator import ReportGenerator

        client = FPFClient()
        client.load_from_file(file)

        generator = ReportGenerator(client.spec)
        print(f"Generating HTML report to {output}...")
        generator.generate_report(Path(output), include_analysis=include_analysis)

        print_success(f"Report generated at {output}")
        return True
    except Exception as e:
        logger.error("Error generating report: %s", e, exc_info=True)
        print_error(f"Error generating report: {e!s}")
        return False
