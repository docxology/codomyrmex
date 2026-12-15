"""Build, inspect and smoke-test a local distribution pair without publishing.

Run ``uv run --locked python scripts/release/verify_build.py`` from the root.
The output directory must be empty to avoid mixing artifacts from other runs.
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from codomyrmex import __version__
from codomyrmex.release import PackageBuilder, PackageMetadata


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--version", default=__version__, help="Expected package version"
    )
    parser.add_argument("--out-dir", type=Path, default=Path("dist"))
    args = parser.parse_args()
    if args.out_dir.exists() and any(args.out_dir.iterdir()):
        parser.error(f"Output directory must be empty: {args.out_dir}")
    report = PackageBuilder(
        PackageMetadata(version=args.version), output_dir=args.out_dir
    ).build()
    if not report.success:
        raise SystemExit("\n".join(report.warnings))
    wheel = next(item.path for item in report.artifacts if item.format == "wheel")
    with TemporaryDirectory(prefix="codomyrmex-install-") as directory:
        env = Path(directory) / "venv"
        subprocess.run(["uv", "venv", "--python", sys.executable, env], check=True)
        bin_dir = env / ("Scripts" if sys.platform == "win32" else "bin")
        python = bin_dir / "python"
        cli = bin_dir / "codomyrmex"
        subprocess.run(
            ["uv", "pip", "install", "--python", python, wheel],
            check=True,
            cwd=directory,
        )
        subprocess.run(
            [
                python,
                "-I",
                "-c",
                "from importlib.metadata import version; import codomyrmex as c; "
                "import sys; "
                "assert c.get_version() == c.__version__ == version('codomyrmex') "
                "== sys.argv[1]; assert 'release' in c.list_modules()",
                args.version,
            ],
            check=True,
            cwd=directory,
        )
        clean_env = os.environ.copy()
        for key in ("PYTHONHOME", "PYTHONPATH", "PYTHONUSERBASE", "VIRTUAL_ENV"):
            clean_env.pop(key, None)
        installed = subprocess.check_output(
            [cli, "--version"], cwd=directory, env=clean_env, text=True
        )
        if installed.strip() != args.version:
            raise SystemExit(f"Unexpected CLI version: {installed!r}")
        subprocess.run([cli, "--help"], cwd=directory, env=clean_env, check=True)
    for artifact in report.artifacts:
        print(f"{artifact.sha256}  {artifact.filename}")


if __name__ == "__main__":
    main()
