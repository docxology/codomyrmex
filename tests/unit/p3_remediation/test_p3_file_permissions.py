"""
TDD regression tests for P3 CodeQL overly-permissive chmod remediation.

Zero-Mock compliant — uses real file operations.
"""

import os
import stat

import pytest

from codomyrmex.ci_cd_automation.build import synthesize_build_artifact


@pytest.mark.unit
class TestBuildArtifactPermissions:
    """Verify synthesized build artifacts have secure permissions."""

    @pytest.mark.skipif(os.name != "posix", reason="POSIX permission bits")
    @pytest.mark.parametrize("suffix", [".py", ".sh"])
    def test_synthesized_artifact_has_owner_only_permissions(self, tmp_path, suffix):
        """Synthesized artifact must have mode 0o700 (owner rwx only)."""
        source = tmp_path / f"source{suffix}"
        source.write_text("# build input\n", encoding="utf-8")
        source.chmod(0o644)
        target = tmp_path / "bin" / "program"

        assert synthesize_build_artifact(source, target, "executable")
        assert "# build input" in target.read_text(encoding="utf-8")
        assert stat.S_IMODE(target.stat().st_mode) == 0o700
        assert stat.S_IMODE(source.stat().st_mode) == 0o644
