"""Integration tests for security_audit.py — security + crypto + maintenance + system_discovery."""

import sys
from pathlib import Path

import pytest

# Ensure src is importable
sys.path.insert(0, str(Path(__file__).parent.parent))


def _matplotlib_available() -> bool:
    """Check if matplotlib is installed (needed by system_discovery → data_visualization)."""
    try:
        import importlib

        importlib.import_module("matplotlib")
        return True
    except ImportError:
        return False


class TestSecurityImports:
    """Verify codomyrmex.security imports used in security_audit."""

    def test_import_security_module(self):
        """codomyrmex.security module is importable."""
        from codomyrmex import security

        assert security is not None

    def test_import_security_submodules(self):
        """Security submodules (scanning, secrets, audit) are importable."""
        from codomyrmex.security import audit, scanning, secrets

        assert audit is not None
        assert scanning is not None
        assert secrets is not None

    def test_digital_security_optional(self):
        """The integration binds each available public function independently."""
        from src import security_audit

        from codomyrmex.security import digital

        assert security_audit.HAS_DIGITAL_SECURITY
        assert security_audit.scan_secrets is digital.scan_secrets
        assert security_audit.scan_vulnerabilities is digital.scan_vulnerabilities
        assert security_audit.audit_code_security is digital.audit_code_security

    def test_code_summary_uses_completed_report_counts_only(self):
        from datetime import UTC, datetime

        from src.security_audit import _code_summary

        from codomyrmex.security.digital import VulnerabilityReport

        report = VulnerabilityReport(
            scan_id="sample",
            timestamp=datetime(2026, 1, 1, tzinfo=UTC),
            target_path="example.py",
            scan_status="completed",
            vulnerabilities=[{"label": "example"}],
        )
        assert _code_summary(report) == {
            "vulnerabilities": {"type": "VulnerabilityReport", "count": 1},
            "code_audit": {"result_type": "list", "count": 1},
        }
        report.scan_status = "failed"
        failed = _code_summary(report)
        assert "error" in failed["vulnerabilities"] and "error" in failed["code_audit"]


def _mnemonic_available() -> bool:
    """Check if the mnemonic package is installed (needed by crypto.currency)."""
    try:
        import importlib

        importlib.import_module("mnemonic")
        return True
    except ImportError:
        return False


@pytest.mark.skipif(
    not _mnemonic_available(),
    reason="codomyrmex.crypto requires 'mnemonic' package (uv sync --extra crypto)",
)
class TestCryptoImports:
    """Verify codomyrmex.crypto imports used in security_audit."""

    def test_import_crypto_module(self):
        """codomyrmex.crypto top-level is importable."""
        from codomyrmex import crypto

        assert crypto is not None

    def test_import_crypto_graphy_hashing(self):
        """crypto.graphy.hashing submodule is importable."""
        from codomyrmex.crypto.graphy import hashing

        assert hashing is not None

    def test_import_hash_data(self):
        """hash_data function is importable from crypto.graphy.hashing."""
        from codomyrmex.crypto.graphy.hashing import hash_data

        assert callable(hash_data)

    def test_import_verify_hash(self):
        """verify_hash function is importable from crypto.graphy.hashing."""
        from codomyrmex.crypto.graphy.hashing import verify_hash

        assert callable(verify_hash)

    def test_hash_data_produces_hex_string(self):
        """hash_data(b'test', 'sha256') returns a hex string."""
        from codomyrmex.crypto.graphy.hashing import hash_data

        result = hash_data(b"test data", "sha256")
        assert isinstance(result, str)
        assert len(result) > 0

    def test_verify_hash_round_trip(self):
        """verify_hash correctly verifies a hash produced by hash_data."""
        from codomyrmex.crypto.graphy.hashing import hash_data, verify_hash

        data = b"round trip verification test"
        digest = hash_data(data, "sha256")
        assert verify_hash(data, digest, "sha256") is True


class TestMaintenanceImports:
    """Verify codomyrmex.maintenance imports used in security_audit."""

    def test_import_analyze_project_structure(self):
        """analyze_project_structure is importable and callable."""
        from codomyrmex.maintenance import analyze_project_structure

        assert callable(analyze_project_structure)

    def test_import_check_dependencies(self):
        """check_dependencies is importable and callable."""
        from codomyrmex.maintenance import check_dependencies

        assert callable(check_dependencies)


@pytest.mark.skipif(
    not _matplotlib_available(),
    reason="system_discovery requires matplotlib via data_visualization (uv sync --extra data_visualization)",
)
class TestSystemDiscoveryImports:
    """Verify codomyrmex.system_discovery imports used in security_audit."""

    def test_import_system_discovery(self):
        """SystemDiscovery is importable and constructable."""
        from codomyrmex.system_discovery import SystemDiscovery

        discovery = SystemDiscovery()
        assert discovery is not None

    def test_import_capability_scanner(self):
        """CapabilityScanner is importable and constructable."""
        from codomyrmex.system_discovery import CapabilityScanner

        scanner = CapabilityScanner()
        assert scanner is not None

    def test_import_health_checker(self):
        """HealthChecker is importable."""
        from codomyrmex.system_discovery import HealthChecker

        assert HealthChecker is not None


class TestSecurityAuditModule:
    """Functional tests for SecurityAudit class."""

    def test_has_security_modules_flag(self):
        """HAS_SECURITY_MODULES flag is True in security_audit.py."""
        from src.security_audit import HAS_SECURITY_MODULES

        assert HAS_SECURITY_MODULES is True

    def test_security_audit_instantiation(self):
        """SecurityAudit can be instantiated without errors."""
        from src.security_audit import HAS_SYSTEM_DISCOVERY, SecurityAudit

        auditor = SecurityAudit()
        assert auditor is not None
        if HAS_SYSTEM_DISCOVERY:
            assert auditor.discovery is not None
            assert auditor.scanner is not None

    def test_hash_and_verify_bytes(self):
        """hash_and_verify() with bytes returns correct structure."""
        from src.security_audit import HAS_CRYPTO_MODULE, SecurityAudit

        if not HAS_CRYPTO_MODULE:
            pytest.skip("crypto module requires 'mnemonic' package")

        auditor = SecurityAudit()
        result = auditor.hash_and_verify(b"test data", "sha256")
        assert isinstance(result, dict)
        assert result["verified"] is True
        assert result["algorithm"] == "sha256"
        assert isinstance(result["hex_digest"], str)
        assert result["data_length"] == 9

    def test_hash_and_verify_string(self):
        """hash_and_verify() with string auto-encodes to bytes."""
        from src.security_audit import HAS_CRYPTO_MODULE, SecurityAudit

        if not HAS_CRYPTO_MODULE:
            pytest.skip("crypto module requires 'mnemonic' package")

        auditor = SecurityAudit()
        result = auditor.hash_and_verify("hello world", "sha256")
        assert result["verified"] is True
        assert result["data_length"] == 11

    def test_system_health_returns_dict(self):
        """system_health() returns dict with expected keys."""
        from src.security_audit import SecurityAudit

        auditor = SecurityAudit()
        result = auditor.system_health()
        assert isinstance(result, dict)
        assert "discovery_type" in result
        assert "scanner_type" in result
        assert "modules_found" in result
        assert isinstance(result["modules_found"], int)

    def test_audit_path_returns_dict(self, tmp_path):
        """Backend availability is distinct from the validity of a local path."""
        from src.security_audit import SecurityAudit

        missing = tmp_path / "absent"
        result = SecurityAudit().audit_path(missing)
        assert result["path"] == str(missing)
        assert result["security_available"] is True
        assert result["error"] == "path_not_found"
        assert not result["pattern_hits"]

    def test_project_deps_returns_dict(self, tmp_path):
        """Return the selected tree and installed dependency status."""
        from src.security_audit import SecurityAudit

        (tmp_path / "example.py").write_text("value = 2\n")
        result = SecurityAudit().project_deps(tmp_path)
        assert result["path"] == str(tmp_path)
        assert result["structure"]["directories"]["root"]["files_list"] == [
            "example.py"
        ]
        assert "error" not in result["structure"]
        assert "error" not in result["dependencies"]
        assert isinstance(result["dependencies"]["core"]["pydantic"]["installed"], bool)
