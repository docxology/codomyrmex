"""Security Audit — demonstrates codomyrmex security, crypto, maintenance, system_discovery.

Integrates with:
- codomyrmex.security for vulnerability scanning, secret detection, code audit
- codomyrmex.crypto.graphy.hashing for cryptographic hash operations
- codomyrmex.maintenance for project structure and dependency analysis
- codomyrmex.system_discovery for module health and capability scanning
- codomyrmex.logging_monitoring for structured logging

Example:
    >>> auditor = SecurityAudit()
    >>> health = auditor.system_health()
    >>> print(health["modules_found"])
    >>> hashed = auditor.hash_and_verify(b"secret data")
    >>> print(hashed["verified"])
"""

from pathlib import Path
from typing import Any

from codomyrmex.logging_monitoring import get_logger
from codomyrmex.maintenance import analyze_project_structure, check_dependencies

HAS_SECURITY_MODULES = True  # Exported for integration tests

# system_discovery → data_visualization → matplotlib (optional dep)
try:
    from codomyrmex.system_discovery import (
        CapabilityScanner,
        HealthChecker,
        SystemDiscovery,
    )

    HAS_SYSTEM_DISCOVERY = True
except ImportError:
    HAS_SYSTEM_DISCOVERY = False
    SystemDiscovery = None  # type: ignore[assignment,misc]
    CapabilityScanner = None  # type: ignore[assignment,misc]
    HealthChecker = None  # type: ignore[assignment,misc]

# crypto import is conditional: codomyrmex.crypto.__init__ imports currency
# which requires the optional 'mnemonic' package. Fail explicitly when absent.
try:
    from codomyrmex.crypto.graphy.hashing import hash_data, verify_hash

    HAS_CRYPTO_MODULE = True
except ImportError:
    HAS_CRYPTO_MODULE = False
    hash_data = None  # type: ignore[assignment]
    verify_hash = None  # type: ignore[assignment]

logger = get_logger(__name__)

# The digital package exposes each optional backend independently.
try:
    from codomyrmex.security import digital
except ImportError:
    digital = None

scan_vulnerabilities = getattr(digital, "scan_vulnerabilities", None)
scan_secrets = getattr(digital, "scan_secrets", None)
audit_code_security = getattr(digital, "audit_code_security", None)
HAS_DIGITAL_SECURITY = any(
    callable(backend)
    for backend in (scan_vulnerabilities, scan_secrets, audit_code_security)
)


def _code_summary(report: Any) -> dict[str, dict[str, Any]]:
    """Summarize a code-only report without exposing individual matches."""
    if report.scan_status != "completed":
        return {
            "vulnerabilities": {"error": "scan_failed"},
            "code_audit": {"error": "audit_failed"},
        }
    findings = report.vulnerabilities
    return {
        "vulnerabilities": {"count": len(findings), "type": type(report).__name__},
        "code_audit": {"count": len(findings), "result_type": type(findings).__name__},
    }


class SecurityAudit:
    """Demonstrates security + crypto + maintenance + system_discovery integration.

    Provides a unified interface for security scanning, cryptographic
    operations, project health checking, and system introspection.

    Attributes:
        discovery: SystemDiscovery instance for module discovery.
        scanner: CapabilityScanner for scanning module capabilities.

    Example:
        >>> auditor = SecurityAudit()
        >>> print(auditor.hash_and_verify(b"hello world")["algorithm"])
    """

    def __init__(self) -> None:
        """Initialize SecurityAudit with system discovery (when available)."""
        self.discovery = SystemDiscovery() if HAS_SYSTEM_DISCOVERY else None
        self.scanner = CapabilityScanner() if HAS_SYSTEM_DISCOVERY else None
        logger.info(
            "SecurityAudit initialized (system_discovery=%s)", HAS_SYSTEM_DISCOVERY
        )

    def hash_and_verify(
        self,
        data: bytes | str,
        algorithm: str = "sha256",
    ) -> dict[str, Any]:
        """Hash data and verify the hash using codomyrmex.crypto.

        Demonstrates the crypto.graphy.hashing submodule for
        SHA-256 (default) hashing and hash verification.

        Args:
            data: Data to hash. Strings are UTF-8 encoded.
            algorithm: Hash algorithm (sha256, sha512, md5, blake2b).

        Returns:
            Dictionary with:
            - data_length: int
            - algorithm: str
            - hex_digest: str
            - verified: bool (re-verified against same data)

        Raises:
            ImportError: If codomyrmex.crypto is not available (mnemonic dep missing).
        """
        if not HAS_CRYPTO_MODULE:
            raise ImportError(
                "codomyrmex.crypto requires the 'mnemonic' package. "
                "Install with: uv sync --extra crypto"
            )

        if isinstance(data, str):
            data = data.encode("utf-8")

        hex_digest = hash_data(data, algorithm)
        verified = verify_hash(data, hex_digest, algorithm)

        logger.debug(f"Hashed {len(data)} bytes with {algorithm}, verified={verified}")
        return {
            "data_length": len(data),
            "algorithm": algorithm,
            "hex_digest": hex_digest,
            "verified": verified,
        }

    def audit_path(self, path: str | Path) -> dict[str, Any]:
        """Run security audit on a file or directory.

        Summarizes local code and pattern checks when available. Dependency
        services and raw matches are excluded from this example.

        Args:
            path: Path to file or directory to audit.

        Returns:
            Dictionary with vulnerability and sensitive-pattern scan summary.
        """
        path_str = str(path)
        logger.info(
            "Running security audit", extra={"path_basename": Path(path_str).name}
        )

        result: dict[str, Any] = {
            "path": path_str,
            "security_available": HAS_DIGITAL_SECURITY,
            "vulnerabilities": {},
            "pattern_hits": {},
            "code_audit": {},
        }

        if not HAS_DIGITAL_SECURITY:
            result["note"] = "Digital security backend not installed"
            return result
        if not Path(path).exists():
            result["error"] = "path_not_found"
            return result

        if scan_vulnerabilities is not None:
            try:
                # The code audit helper performs this same check. Reuse its data.
                report = scan_vulnerabilities(path_str, scan_types=["code"])
                result.update(_code_summary(report))
            except Exception:
                result["vulnerabilities"] = {"error": "scan_failed"}
                result["code_audit"] = {"error": "audit_failed"}

        else:
            result["vulnerabilities"] = {"error": "backend_unavailable"}
            if audit_code_security is None:
                result["code_audit"] = {"error": "backend_unavailable"}
            else:
                try:
                    audit = audit_code_security(path_str)
                    result["code_audit"] = {
                        "result_type": type(audit).__name__,
                        "count": len(audit),
                    }
                except Exception:
                    result["code_audit"] = {"error": "audit_failed"}

        if scan_secrets is None:
            result["pattern_hits"] = {"error": "backend_unavailable"}
        else:
            try:
                result["pattern_hits"] = {"count": len(scan_secrets(path_str))}
            except Exception:
                result["pattern_hits"] = {"error": "scan_failed"}

        return result

    def system_health(self) -> dict[str, Any]:
        """Run system health check using system_discovery.

        Uses SystemDiscovery and CapabilityScanner to enumerate
        available codomyrmex modules and their health status.

        Returns:
            Dictionary with:
            - modules_found: int (discovered modules)
            - discovery_type: str (class name)
            - scanner_type: str (class name)
            - health_checker: str (class name)
        """
        logger.info("Running system health check")

        result: dict[str, Any] = {
            "discovery_type": type(self.discovery).__name__,
            "scanner_type": type(self.scanner).__name__,
            "health_checker": HealthChecker.__name__
            if HAS_SYSTEM_DISCOVERY
            else "unavailable",
            "modules_found": 0,
        }

        if not HAS_SYSTEM_DISCOVERY or self.discovery is None:
            result["note"] = (
                "system_discovery requires matplotlib (uv sync --extra data_visualization)"
            )
            return result

        try:
            scan = self.discovery.scan_system()
            modules = scan.get("modules", {}) if isinstance(scan, dict) else {}
            result["modules_found"] = len(modules)
            result["module_names"] = (
                list(modules.keys())[:10] if isinstance(modules, dict) else []
            )
        except Exception as e:
            logger.warning(f"scan_system failed: {e}")
            result["error"] = str(e)

        return result

    def project_deps(self, path: str | Path = ".") -> dict[str, Any]:
        """Analyze project structure and dependencies via maintenance.

        Inspect the requested directory and the current Python environment.

        Args:
            path: Path to project root directory.

        Returns:
            Dictionary with structure and dependency analysis.
        """
        path_str = str(path)
        logger.info(f"Analyzing project deps at: {path_str}")

        result: dict[str, Any] = {
            "path": path_str,
            "structure": {},
            "dependencies": {},
        }

        try:
            structure = analyze_project_structure(path_str)
            result["structure"] = (
                structure if isinstance(structure, dict) else {"raw": str(structure)}
            )
        except Exception as e:
            logger.warning(f"analyze_project_structure failed: {e}")
            result["structure"] = {"error": str(e)}

        try:
            deps = check_dependencies()
            result["dependencies"] = (
                deps if isinstance(deps, dict) else {"raw": str(deps)}
            )
        except Exception as e:
            logger.warning(f"check_dependencies failed: {e}")
            result["dependencies"] = {"error": str(e)}

        return result
