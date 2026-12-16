#!/usr/bin/env python3
"""Launch the local Admin dashboard. Pass --open to open it once it is ready."""

import argparse
import sys
from pathlib import Path

_PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(_PROJECT_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT / "src"))

from codomyrmex.utils.cli_helpers import print_error, print_info, setup_logging
from codomyrmex.website.launch import (
    add_admin_arguments,
    bind_admin,
    prepare_dashboard,
    serve_admin,
)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Launch Codomyrmex Dashboard")
    add_admin_arguments(parser)
    parser.add_argument(
        "--no-setup", action="store_true", help="Reuse the existing generated dashboard"
    )
    return parser.parse_args(argv)


def main() -> int:
    args = parse_args()
    setup_logging(level="INFO")
    try:
        prepare_dashboard(_PROJECT_ROOT, generate=not args.no_setup)
        with bind_admin(_PROJECT_ROOT, args.host, args.port) as server:
            return serve_admin(server, open_browser=args.open)
    except KeyboardInterrupt:
        print_info("\nDashboard stopped.")
        return 0
    except (OSError, ValueError) as exc:
        print_error(f"Could not launch Codomyrmex Admin: {exc}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
