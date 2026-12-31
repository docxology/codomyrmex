"""Exercise scoped documentation repairs on real temporary trees."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest
from tests.support.repo_paths import PACKAGE_ROOT, REPO_ROOT

SCRIPTS = PACKAGE_ROOT / "documentation/scripts"
ENRICH = REPO_ROOT / "scripts/maintenance/enrich_boilerplate_docs.py"


def _run(script: Path, root: Path, *flags: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(script), "--repo-root", str(root), *flags],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=False,
        timeout=30,
    )


def _write(path: Path, data: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(data, encoding="utf-8")


@pytest.mark.parametrize(
    ("script", "target", "original", "expected"),
    [
        (SCRIPTS / "fix_markdown_newlines.py", "docs/demo.md", r"# A\n\nB", "# A\n\nB"),
        (
            SCRIPTS / "fix_placeholders.py",
            "tests/unit/SPEC.md",
            "Requirement 1",
            "Unit Tests",
        ),
        (
            SCRIPTS / "fix_placeholders.py",
            "docs/SPEC.md",
            "Core Concept",
            "Documentation Specification",
        ),
        (
            SCRIPTS / "fix_script_specs.py",
            "scripts/demo/SPEC.md",
            None,
            "scripts/demo - Functional Specification",
        ),
        (
            ENRICH,
            "src/codomyrmex/demo/README.md",
            "Internal module for the Codomyrmex ecosystem.",
            "# Demo",
        ),
    ],
)
def test_repair_modes(
    tmp_path: Path, script: Path, target: str, original: str | None, expected: str
) -> None:
    path = tmp_path / target
    path.parent.mkdir(parents=True)
    if original is not None:
        _write(path, original)
    _write(tmp_path / "README.md", "# Root\n")

    for flags, code in [
        (("--help",), 0),
        ((), 2),
        (("--dry-run", "--apply"), 2),
        (("--dry-run",), 0),
    ]:
        result = _run(script, tmp_path, *flags)
        assert result.returncode == code, result.stderr
        if flags == ("--dry-run",):
            assert target in result.stdout
        if original is None:
            assert not path.exists()
        else:
            assert path.read_bytes() == original.encode()

    result = _run(script, tmp_path, "--apply")
    assert result.returncode == 0, result.stderr
    content = path.read_text(encoding="utf-8")
    assert expected in content
    if target == "tests/unit/SPEC.md":
        assert "[Root](../../README.md)" in content
    second = _run(script, tmp_path, "--dry-run")
    assert second.returncode == 0, second.stderr
    assert target not in second.stdout


def test_placeholder_repair_preserves_populated_examples(tmp_path: Path) -> None:
    script = SCRIPTS / "fix_placeholders.py"
    populated = tmp_path / "src/codomyrmex/examples/SPEC.md"
    generated = tmp_path / "config/api/examples/SPEC.md"
    populated.parent.mkdir(parents=True)
    generated.parent.mkdir(parents=True)
    original = (PACKAGE_ROOT / "examples/SPEC.md").read_bytes()
    assert b"## Core Concept" in original and b"## Contents" in original
    populated.write_bytes(original)
    template = (REPO_ROOT / "config/api/examples/SPEC.md").read_bytes()
    generated.write_bytes(template)
    narrative = tmp_path / "tests/unit/SPEC.md"
    prose = "# Unit tests\n\nRequirement 1 covers invalid inputs.\n"
    _write(narrative, prose)

    for mode in ("--dry-run", "--apply"):
        result = _run(script, tmp_path, mode)
        assert result.returncode == 0, result.stderr
        assert result.stdout.splitlines() == ["config/api/examples/SPEC.md"]
        assert populated.read_bytes() == original
        assert narrative.read_bytes() == prose.encode()
        if mode == "--dry-run":
            assert generated.read_bytes() == template

    repaired = generated.read_bytes()
    assert b"## Purpose" in repaired and b"[REQUIREMENT 1:" not in repaired
    assert repaired.endswith(template[template.index(b"## Navigation") :])
    preview = _run(script, tmp_path, "--dry-run")
    assert preview.returncode == 0 and not preview.stdout


def test_repairs_preserve_protected_paths(tmp_path: Path) -> None:
    _write(tmp_path / ".gitmodules", '[submodule "extra"]\npath = scripts/extra\n')
    _write(tmp_path / "scripts/nested/.git", "gitdir: ../other\n")
    _write(
        tmp_path / "scripts/edited/SPEC.md",
        "# Hand-written\n\nFunctional requirements for this CLI include validation.",
    )
    _write(tmp_path / "scripts/edited/deeper/demo.md", "# Example\nUse \\n here.\n")
    _write(tmp_path / "scripts/extra/file.md", r"# External\nexample")
    _write(tmp_path / "docs/modules/demo/README.md", r"# Generated\nexample")
    _write(tmp_path / "tests/unit/SPEC.md", "<!-- agents: curated -->\nRequirement 1")
    _write(
        tmp_path / "projects/demo/README.md",
        "<!-- readme: curated -->\nInternal module for the Codomyrmex ecosystem.",
    )
    _write(tmp_path / "content.txt", r"# Link\nexample")
    (tmp_path / "guide.md").symlink_to(tmp_path / "content.txt")

    def snapshot() -> dict[Path, bytes]:
        return {p: p.read_bytes() for p in tmp_path.rglob("*") if p.is_file()}

    before = snapshot()
    for script in (
        SCRIPTS / "fix_markdown_newlines.py",
        SCRIPTS / "fix_placeholders.py",
        SCRIPTS / "fix_script_specs.py",
        ENRICH,
    ):
        result = _run(script, tmp_path, "--apply")
        assert result.returncode == 0, result.stderr
        assert snapshot() == before


def test_invalid_markdown_is_reported(tmp_path: Path) -> None:
    (tmp_path / "invalid.md").write_bytes(b"\xff")
    result = _run(SCRIPTS / "fix_markdown_newlines.py", tmp_path, "--dry-run")
    assert result.returncode != 0
    assert (tmp_path / "invalid.md").read_bytes() == b"\xff"
