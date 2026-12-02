"""
Deployment Orchestrator for Codomyrmex CI/CD Automation Module.

Provides comprehensive deployment orchestration, environment management,
and release coordination capabilities.
"""

import importlib
import json
import os
import shlex
import shutil
import socket
import subprocess
import tempfile
from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import Enum
from typing import Any

from codomyrmex.ci_cd_automation.exceptions import RollbackError
from codomyrmex.validation.schemas.infra import DeploymentStatus

# Optional imports handled gracefully at runtime
docker: Any | None = None
try:
    docker = importlib.import_module("docker")
except ImportError:
    docker = None

kubernetes: Any | None = None
try:
    kubernetes = importlib.import_module("kubernetes")
    importlib.import_module("kubernetes.client")
    importlib.import_module("kubernetes.config")
except ImportError:
    kubernetes = None

requests: Any | None = None
try:
    requests = importlib.import_module("requests")
except ImportError:
    requests = None

yaml: Any | None = None
try:
    yaml = importlib.import_module("yaml")
except ImportError:
    yaml = None

from codomyrmex.logging_monitoring import get_logger

# Add project root to Python path
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.abspath(os.path.join(SCRIPT_DIR, "..", ".."))

logger = get_logger(__name__)


class EnvironmentType(Enum):
    """Types of deployment environments."""

    DEVELOPMENT = "development"
    STAGING = "staging"
    PRODUCTION = "production"
    TESTING = "testing"


@dataclass
class Environment:
    """Deployment environment configuration."""

    name: str
    type: EnvironmentType
    host: str
    port: int = 22
    user: str = "deploy"
    key_path: str | None = None
    docker_registry: str | None = None
    kubernetes_context: str | None = None
    variables: dict[str, str] = field(default_factory=dict)
    pre_deploy_hooks: list[str] = field(default_factory=list)
    post_deploy_hooks: list[str] = field(default_factory=list)
    health_checks: list[dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        """Convert environment to dictionary format."""
        return {
            "name": self.name,
            "type": self.type.value,
            "host": self.host,
            "port": self.port,
            "user": self.user,
            "key_path": self.key_path,
            "docker_registry": self.docker_registry,
            "kubernetes_context": self.kubernetes_context,
            "variables": self.variables,
            "pre_deploy_hooks": self.pre_deploy_hooks,
            "post_deploy_hooks": self.post_deploy_hooks,
            "health_checks": self.health_checks,
        }


@dataclass(frozen=True)
class _KubernetesDeploymentSnapshot:
    """Immutable snapshot of live Kubernetes Deployment state."""

    revision: int | None = None
    generation: int | None = None
    observed_generation: int | None = None
    template_json: str | None = None
    spec_replicas: int | None = None
    replicas: int | None = None
    updated_replicas: int | None = None
    ready_replicas: int | None = None
    available_replicas: int | None = None
    unavailable_replicas: int | None = None


@dataclass(frozen=True)
class _KubernetesRollbackTarget:
    """Verified Kubernetes Deployment applied during the current rollout."""

    deployment_name: str
    context: str | None = None
    namespace: str | None = None
    pre_apply: _KubernetesDeploymentSnapshot | None = None
    post_apply: _KubernetesDeploymentSnapshot | None = None

    @property
    def resource_key(self) -> tuple[str | None, str | None, str]:
        """Return the stable identity key for this Kubernetes Deployment."""
        return (self.context, self.namespace, self.deployment_name)


@dataclass(frozen=True)
class _ValidatedRollbackPlan:
    """Pre-validated Kubernetes Deployment rollback plan bound to live state."""

    target: _KubernetesRollbackTarget
    pre_apply: _KubernetesDeploymentSnapshot
    pre_revision: int
    pre_template_json: str
    post_apply: _KubernetesDeploymentSnapshot
    post_revision: int


def _parse_positive_int(value: Any) -> int | None:
    """Parse a strictly positive integer from a Kubernetes JSON field."""
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value if value > 0 else None
    if isinstance(value, str):
        stripped = value.strip()
        if not stripped:
            return None
        try:
            parsed = int(stripped)
        except ValueError:
            return None
        return parsed if parsed > 0 else None
    return None


def _parse_non_negative_int(value: Any) -> int | None:
    """Parse a non-negative integer from a Kubernetes JSON status field."""
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value if value >= 0 else None
    if isinstance(value, str):
        stripped = value.strip()
        if not stripped:
            return None
        try:
            parsed = int(stripped)
        except ValueError:
            return None
        return parsed if parsed >= 0 else None
    return None


def _canonicalize_k8s_template(template: Any) -> str | None:
    """Serialize ``spec.template`` to canonical JSON without ``pod-template-hash``."""
    if not isinstance(template, dict) or not template:
        return None
    cleaned_template = dict(template)
    raw_meta = cleaned_template.get("metadata")
    if isinstance(raw_meta, dict):
        raw_labels = raw_meta.get("labels")
        if isinstance(raw_labels, dict) and "pod-template-hash" in raw_labels:
            cleaned_labels = {
                k: v for k, v in raw_labels.items() if k != "pod-template-hash"
            }
            cleaned_meta = dict(raw_meta)
            if cleaned_labels:
                cleaned_meta["labels"] = cleaned_labels
            else:
                cleaned_meta.pop("labels", None)
            if cleaned_meta:
                cleaned_template["metadata"] = cleaned_meta
            else:
                cleaned_template.pop("metadata", None)
    if not cleaned_template:
        return None
    return json.dumps(cleaned_template, sort_keys=True, separators=(",", ":"))


def _parse_k8s_deployment_snapshot(
    payload: Any,
) -> _KubernetesDeploymentSnapshot | None:
    """Build a ``_KubernetesDeploymentSnapshot`` from ``kubectl get -o json`` output."""
    if not isinstance(payload, dict):
        return None
    kind = payload.get("kind")
    if kind is not None and kind != "Deployment":
        return None
    metadata = payload.get("metadata")
    metadata_dict = metadata if isinstance(metadata, dict) else {}
    annotations = metadata_dict.get("annotations")
    annotations_dict = annotations if isinstance(annotations, dict) else {}
    spec = payload.get("spec")
    spec_dict = spec if isinstance(spec, dict) else {}
    status = payload.get("status")
    status_dict = status if isinstance(status, dict) else {}

    return _KubernetesDeploymentSnapshot(
        revision=_parse_positive_int(
            annotations_dict.get("deployment.kubernetes.io/revision")
        ),
        generation=_parse_positive_int(metadata_dict.get("generation")),
        observed_generation=_parse_positive_int(status_dict.get("observedGeneration")),
        template_json=_canonicalize_k8s_template(spec_dict.get("template")),
        spec_replicas=_parse_non_negative_int(spec_dict.get("replicas")),
        replicas=_parse_non_negative_int(status_dict.get("replicas")),
        updated_replicas=_parse_non_negative_int(status_dict.get("updatedReplicas")),
        ready_replicas=_parse_non_negative_int(status_dict.get("readyReplicas")),
        available_replicas=_parse_non_negative_int(
            status_dict.get("availableReplicas")
        ),
        unavailable_replicas=_parse_non_negative_int(
            status_dict.get("unavailableReplicas")
        ),
    )


def _extract_image_tag(image: str) -> str | None:
    """Extract the tag component from an image reference, ignoring digests and registry ports."""
    stripped = image.strip()
    if not stripped:
        return None
    without_digest = stripped.split("@", 1)[0]
    if not without_digest:
        return None
    last_slash = without_digest.rfind("/")
    last_colon = without_digest.rfind(":")
    if last_colon <= last_slash + 1:
        return None
    tag = without_digest[last_colon + 1 :].strip()
    return tag or None


def _snapshot_matches_version(
    snapshot: _KubernetesDeploymentSnapshot,
    expected_version: str,
) -> bool:
    """Verify that a Deployment snapshot's revisioned ``spec.template`` matches *expected_version*."""
    expected = expected_version.strip()
    if not expected or not snapshot.template_json:
        return False
    try:
        template = json.loads(snapshot.template_json)
    except (TypeError, ValueError):
        return False
    if not isinstance(template, dict):
        return False

    metadata = template.get("metadata")
    labels = metadata.get("labels") if isinstance(metadata, dict) else None
    if isinstance(labels, dict):
        present_versions: list[str] = []
        for key in ("app.kubernetes.io/version", "version"):
            raw_val = labels.get(key)
            if isinstance(raw_val, str) and raw_val.strip():
                present_versions.append(raw_val.strip())
        if present_versions:
            return all(val == expected for val in present_versions)

    pod_spec = template.get("spec")
    containers = pod_spec.get("containers") if isinstance(pod_spec, dict) else None
    if not isinstance(containers, list):
        return False
    for container in containers:
        if not isinstance(container, dict):
            continue
        raw_image = container.get("image")
        if not isinstance(raw_image, str):
            continue
        image = raw_image.strip()
        if not image:
            continue
        if image == expected or _extract_image_tag(image) == expected:
            return True
    return False


@dataclass
class Deployment:
    """Deployment configuration and status."""

    name: str
    version: str
    environment: Environment
    artifacts: list[str]
    strategy: str = "rolling"  # rolling, blue_green, canary
    timeout: int = 1800  # 30 minutes
    rollback_on_failure: bool = True
    status: DeploymentStatus = DeploymentStatus.PENDING
    created_at: datetime | None = None
    started_at: datetime | None = None
    finished_at: datetime | None = None
    duration: float = 0.0
    logs: list[str] = field(default_factory=list)
    metrics: dict[str, Any] = field(default_factory=dict)
    previous_version: str | None = None

    def __post_init__(self):
        if self.created_at is None:
            self.created_at = datetime.now(UTC)

    def to_dict(self) -> dict[str, Any]:
        """Convert deployment to dictionary format."""
        return {
            "name": self.name,
            "version": self.version,
            "environment": self.environment.to_dict(),
            "artifacts": self.artifacts,
            "strategy": self.strategy,
            "timeout": self.timeout,
            "rollback_on_failure": self.rollback_on_failure,
            "status": self.status.value,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "started_at": self.started_at.isoformat() if self.started_at else None,
            "finished_at": self.finished_at.isoformat() if self.finished_at else None,
            "duration": self.duration,
            "logs": self.logs,
            "metrics": self.metrics,
            "previous_version": self.previous_version,
        }


class DeploymentOrchestrator:
    """
    Comprehensive deployment orchestrator for multiple platforms.

    Features:
    - Multi-platform deployment (Docker, Kubernetes, traditional)
    - Environment management
    - Deployment strategies (rolling, blue-green, canary)
    - Health checking and monitoring
    - Automated rollback
    - Pre and post-deployment hooks
    """

    def __init__(self, config_path: str | None = None):
        """
        Initialize the deployment orchestrator.

        Args:
            config_path: Path to deployment configuration file
        """
        self.config_path = config_path or os.path.join(
            os.getcwd(), "deployment_config.yaml"
        )
        self.environments: dict[str, Environment] = {}
        self.deployments: dict[str, Deployment] = {}
        self.docker_client = None
        self.k8s_client = None
        self._k8s_rollback_targets: dict[str, list[_KubernetesRollbackTarget]] = {}

        # Load configuration
        self._load_config()

        self._initialize_clients()

    def _load_config(self):
        """Load deployment configuration."""
        if os.path.exists(self.config_path):
            try:
                with open(self.config_path) as f:
                    if yaml and (
                        self.config_path.endswith(".yaml")
                        or self.config_path.endswith(".yml")
                    ):
                        config = yaml.safe_load(f)
                    else:
                        config = json.load(f)

                # Load environments
                for env_config in config.get("environments", []):
                    env = Environment(
                        name=env_config["name"],
                        type=EnvironmentType(env_config["type"]),
                        host=env_config["host"],
                        port=env_config.get("port", 22),
                        user=env_config.get("user", "deploy"),
                        key_path=env_config.get("key_path"),
                        docker_registry=env_config.get("docker_registry"),
                        kubernetes_context=env_config.get("kubernetes_context"),
                        variables=env_config.get("variables", {}),
                        pre_deploy_hooks=env_config.get("pre_deploy_hooks", []),
                        post_deploy_hooks=env_config.get("post_deploy_hooks", []),
                        health_checks=env_config.get("health_checks", []),
                    )
                    self.environments[env.name] = env

            except Exception as e:
                logger.warning("Failed to load deployment config: %s", e)

    def _initialize_clients(self):
        """Initialize Docker and Kubernetes clients."""
        if docker:
            try:
                # Construct the client without the SDK's default ``auto``
                # version probe.  The probe opens a connection during every
                # orchestrator construction and can leak a socket when the
                # daemon is intentionally unavailable; actual Docker
                # operations remain lazy and report their own connectivity
                # errors.
                docker_api_version = os.environ.get("DOCKER_API_VERSION", "1.41")
                self.docker_client = docker.from_env(version=docker_api_version)
                logger.info("Docker client configured")
            except Exception as e:
                logger.warning("Failed to initialize Docker client: %s", e)

        if kubernetes:
            try:
                kubernetes.config.load_kube_config()
                self.k8s_client = kubernetes.client.CoreV1Api()
                logger.info("Kubernetes client initialized")
            except Exception as e:
                logger.warning("Failed to initialize Kubernetes client: %s", e)

    def create_deployment(
        self,
        name: str,
        version: str,
        environment_name: str,
        artifacts: list[str],
        **kwargs,
    ) -> Deployment:
        """
        Create a new deployment.

        Args:
            name: Deployment name
            version: Version to deploy
            environment_name: Target environment name
            artifacts: list of artifacts to deploy
            **kwargs: Additional deployment options

        Returns:
            Deployment: Created deployment object
        """
        if environment_name not in self.environments:
            raise ValueError(f"Environment '{environment_name}' not found")

        environment = self.environments[environment_name]

        deployment = Deployment(
            name=name,
            version=version,
            environment=environment,
            artifacts=artifacts,
            strategy=kwargs.get("strategy", "rolling"),
            timeout=kwargs.get("timeout", 1800),
            rollback_on_failure=kwargs.get("rollback_on_failure", True),
            previous_version=kwargs.get("previous_version"),
        )

        self.deployments[name] = deployment
        self._k8s_rollback_targets.pop(name, None)
        logger.info("Created deployment: %s v%s to %s", name, version, environment_name)

        return deployment

    def deploy(self, deployment_name: str) -> Deployment:
        """
        Execute a deployment.

        When a deployment raises or fails post-deploy health checks and
        ``rollback_on_failure`` is enabled, rollback is attempted at most once.
        ``DeploymentStatus.ROLLED_BACK`` is recorded only after a supported
        backend restore completes and is confirmed; unsupported providers,
        missing ``previous_version``, unproven Kubernetes targets, and failed
        restores leave the deployment in ``DeploymentStatus.FAILURE`` with a
        diagnostic log entry.

        Args:
            deployment_name: Name of the deployment to execute

        Returns:
            Deployment: Updated deployment with execution results
        """
        if deployment_name not in self.deployments:
            raise ValueError(f"Deployment '{deployment_name}' not found")

        deployment = self.deployments[deployment_name]

        # Reset deployment state
        deployment.status = DeploymentStatus.RUNNING
        deployment.started_at = datetime.now(UTC)
        deployment.logs = []
        self._k8s_rollback_targets[deployment.name] = []
        logger.info("Starting deployment: %s", deployment_name)

        failure_reason: str | None = None
        try:
            # Execute pre-deployment hooks
            self._execute_hooks(deployment, "pre_deploy")

            # Execute deployment based on environment type
            if deployment.environment.type == EnvironmentType.DEVELOPMENT:
                self._deploy_to_development(deployment)
            elif deployment.environment.type == EnvironmentType.STAGING:
                self._deploy_to_staging(deployment)
            elif deployment.environment.type == EnvironmentType.PRODUCTION:
                self._deploy_to_production(deployment)
            else:
                self._deploy_traditional(deployment)

            # Execute post-deployment hooks
            self._execute_hooks(deployment, "post_deploy")

            # Perform health checks
            if self._perform_health_checks(deployment):
                deployment.status = DeploymentStatus.SUCCESS
                logger.info("Deployment %s completed successfully", deployment_name)
            else:
                failure_reason = (
                    f"Health checks failed for deployment {deployment_name}"
                )
                logger.warning(
                    "Health checks failed for deployment %s", deployment_name
                )
        except Exception as e:
            failure_reason = f"Deployment failed: {e!s}"
            deployment.logs.append(failure_reason)
            logger.error("Deployment %s failed: %s", deployment_name, e)

        if failure_reason is not None:
            self._handle_deployment_failure(deployment)

        # Update timing
        deployment.finished_at = datetime.now(UTC)
        if deployment.started_at:
            deployment.duration = (
                deployment.finished_at - deployment.started_at
            ).total_seconds()

        return deployment

    def _handle_deployment_failure(self, deployment: Deployment) -> None:
        """Finalize a failed deployment, attempting rollback at most once."""
        if not deployment.rollback_on_failure:
            deployment.status = DeploymentStatus.FAILURE
            return

        try:
            self._rollback_deployment(deployment)
        except Exception as rollback_error:
            deployment.logs.append(f"Rollback failed: {rollback_error}")
            logger.error("Rollback failed: %s", rollback_error)
            deployment.status = DeploymentStatus.FAILURE
        else:
            deployment.status = DeploymentStatus.ROLLED_BACK

    def _deploy_to_development(self, deployment: Deployment):
        """Deploy to development environment (typically local Docker)."""
        logger.info(
            "Deploying to development environment: %s", deployment.environment.name
        )

        # Use Docker for development deployments
        if self.docker_client and deployment.artifacts:
            for artifact in deployment.artifacts:
                if artifact.endswith((".tar.gz", ".zip")):
                    # Build and run Docker image
                    image_tag = f"{deployment.name}:{deployment.version}"
                    self._build_docker_image(artifact, image_tag)
                    self._run_docker_container(
                        image_tag, deployment.environment.variables
                    )

    def _deploy_to_staging(self, deployment: Deployment):
        """Deploy to staging environment."""
        logger.info("Deploying to staging environment: %s", deployment.environment.name)

        # Use Docker Compose or similar for staging
        if os.path.exists("docker-compose.yml"):
            self._run_docker_compose(deployment.environment.variables)
        else:
            # Fallback to development-like deployment
            self._deploy_to_development(deployment)

    def _deploy_to_production(self, deployment: Deployment):
        """Deploy to production environment.

        Uses Kubernetes when a Kubernetes client is initialized or an explicit
        ``kubernetes_context`` is configured and YAML manifests are supplied.
        Records each successfully applied Kubernetes ``Deployment`` target so a
        later rolling rollback only undoes proven targets in the same context.
        """
        logger.info(
            "Deploying to production environment: %s", deployment.environment.name
        )

        # Use Kubernetes for production deployments when configured
        if (
            self.k8s_client or deployment.environment.kubernetes_context
        ) and deployment.artifacts:
            for artifact in deployment.artifacts:
                if artifact.endswith((".yaml", ".yml")):
                    applied_targets = self._deploy_to_kubernetes(
                        artifact,
                        deployment.environment.variables,
                        kubernetes_context=deployment.environment.kubernetes_context,
                        timeout=deployment.timeout,
                    )
                    if applied_targets:
                        targets = self._k8s_rollback_targets.setdefault(
                            deployment.name, []
                        )
                        index_by_key = {
                            existing.resource_key: idx
                            for idx, existing in enumerate(targets)
                        }
                        for target in applied_targets:
                            existing_idx = index_by_key.get(target.resource_key)
                            if existing_idx is not None:
                                existing = targets[existing_idx]
                                targets[existing_idx] = _KubernetesRollbackTarget(
                                    deployment_name=existing.deployment_name,
                                    context=existing.context,
                                    namespace=existing.namespace,
                                    pre_apply=existing.pre_apply,
                                    post_apply=target.post_apply,
                                )
                            else:
                                index_by_key[target.resource_key] = len(targets)
                                targets.append(target)
        else:
            # Fallback to traditional or staging-like deployment if k8s not configured
            self._deploy_traditional(deployment)

    def _deploy_traditional(self, deployment: Deployment):
        """Traditional deployment via SSH/rsync."""
        logger.info(
            "Deploying via traditional method to: %s", deployment.environment.name
        )

        # Use rsync/ssh for traditional deployments
        for artifact in deployment.artifacts:
            self._deploy_via_ssh(artifact, deployment.environment)

    def _build_docker_image(self, artifact_path: str, image_tag: str):
        """Build Docker image from artifact."""
        if not self.docker_client:
            raise RuntimeError("Docker client not initialized")
        try:
            # Extract artifact if it's an archive
            if artifact_path.endswith((".tar.gz", ".zip")):
                extract_dir = f"/tmp/{os.path.basename(artifact_path).replace('.tar.gz', '').replace('.zip', '')}"
                if os.path.exists(extract_dir):
                    shutil.rmtree(extract_dir)
                os.makedirs(extract_dir)
                shutil.unpack_archive(artifact_path, extract_dir)

                # Build Docker image
                self.docker_client.images.build(
                    path=extract_dir, tag=image_tag, rm=True
                )

                logger.info("Built Docker image: %s", image_tag)

                # Clean up
                if os.path.exists(extract_dir):
                    shutil.rmtree(extract_dir)

        except Exception as e:
            logger.error("Failed to build Docker image: %s", e)
            raise

    def _run_docker_container(self, image_tag: str, environment_vars: dict[str, str]):
        """Run Docker container."""
        if not self.docker_client:
            raise RuntimeError("Docker client not initialized")
        try:
            container = self.docker_client.containers.run(
                image_tag,
                environment=environment_vars,
                detach=True,
                ports={"8000/tcp": 8000},  # Example port mapping
            )

            logger.info("Started Docker container: %s", container.id)

        except Exception as e:
            logger.error("Failed to run Docker container: %s", e)
            raise

    def _run_docker_compose(self, environment_vars: dict[str, str]):
        """Run Docker Compose deployment."""
        try:
            env = os.environ.copy()
            env.update(environment_vars)

            result = subprocess.run(
                ["docker-compose", "up", "-d", "--build"],
                capture_output=True,
                text=True,
                env=env,
                timeout=300,
            )

            if result.returncode != 0:
                raise Exception(f"Docker Compose failed: {result.stderr}")

            logger.info("Docker Compose deployment completed")

        except Exception as e:
            logger.error("Docker Compose deployment failed: %s", e)
            raise

    @staticmethod
    def _kubectl_base_command(
        kubernetes_context: str | None = None,
        namespace: str | None = None,
    ) -> list[str]:
        """Build the base ``kubectl`` argv scoped to context and namespace."""
        cmd = ["kubectl"]
        if kubernetes_context:
            cmd.extend(["--context", kubernetes_context])
        if namespace:
            cmd.extend(["-n", namespace])
        return cmd

    @staticmethod
    def _bounded_k8s_timeout(deployment_timeout: int | None) -> int:
        """Bound Kubernetes subprocess timeouts between 1 and 300 seconds."""
        if deployment_timeout is None or deployment_timeout <= 0:
            return 300
        return min(int(deployment_timeout), 300)

    @staticmethod
    def _extract_kubernetes_deployments(
        manifest_text: str,
        kubernetes_context: str | None = None,
    ) -> list[_KubernetesRollbackTarget]:
        """Parse Kubernetes ``Deployment`` targets declared in a rendered manifest."""
        if not yaml:
            return []
        targets: list[_KubernetesRollbackTarget] = []
        try:
            docs = list(yaml.safe_load_all(manifest_text))
        except Exception:
            return []

        for doc in docs:
            if not isinstance(doc, dict):
                continue
            if doc.get("kind") != "Deployment":
                continue
            metadata = doc.get("metadata")
            if not isinstance(metadata, dict):
                continue
            resource_name = metadata.get("name")
            if not isinstance(resource_name, str) or not resource_name.strip():
                continue
            raw_namespace = metadata.get("namespace")
            namespace = (
                raw_namespace.strip()
                if isinstance(raw_namespace, str) and raw_namespace.strip()
                else None
            )
            target = _KubernetesRollbackTarget(
                deployment_name=resource_name.strip(),
                context=kubernetes_context,
                namespace=namespace,
            )
            if target not in targets:
                targets.append(target)
        return targets

    def _get_kubernetes_deployment_snapshot(
        self,
        target: _KubernetesRollbackTarget,
        *,
        timeout: int,
        raise_on_error: bool = False,
    ) -> _KubernetesDeploymentSnapshot | None:
        """Inspect live Kubernetes Deployment JSON via ``kubectl get``."""
        cmd = [
            *self._kubectl_base_command(
                kubernetes_context=target.context,
                namespace=target.namespace,
            ),
            "get",
            f"deployment/{target.deployment_name}",
            "-o",
            "json",
        ]
        try:
            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=timeout,
            )
        except Exception as e:
            if raise_on_error:
                raise RuntimeError(
                    f"Failed to inspect Kubernetes deployment "
                    f"'{target.deployment_name}': {e}"
                ) from e
            return None

        if result.returncode != 0:
            if raise_on_error:
                detail = (result.stderr or result.stdout).strip()
                raise RuntimeError(
                    f"Failed to inspect Kubernetes deployment "
                    f"'{target.deployment_name}': "
                    f"{detail or f'exit code {result.returncode}'}"
                )
            return None

        try:
            payload = json.loads(result.stdout)
        except ValueError as e:
            if raise_on_error:
                raise RuntimeError(
                    f"Invalid JSON returned when inspecting Kubernetes deployment "
                    f"'{target.deployment_name}': {e}"
                ) from e
            return None

        snapshot = _parse_k8s_deployment_snapshot(payload)
        if snapshot is None and raise_on_error:
            raise RuntimeError(
                f"Unexpected resource payload when inspecting Kubernetes deployment "
                f"'{target.deployment_name}'"
            )
        return snapshot

    def _require_kubernetes_deployment_snapshot(
        self,
        target: _KubernetesRollbackTarget,
        *,
        deployment: Deployment,
        previous_version: str,
        timeout: int,
        stage: str,
    ) -> _KubernetesDeploymentSnapshot:
        """Read live Kubernetes Deployment state or raise ``RollbackError``."""
        try:
            snapshot = self._get_kubernetes_deployment_snapshot(
                target,
                timeout=timeout,
                raise_on_error=True,
            )
        except Exception as e:
            logger.error("K8s %s inspection failed: %s", stage, e)
            raise RollbackError(
                f"Kubernetes {stage} verification failed for deployment "
                f"'{target.deployment_name}': {e}",
                from_version=deployment.version,
                to_version=previous_version,
            ) from e
        if snapshot is None:
            raise RollbackError(
                f"Kubernetes {stage} verification returned no state for deployment "
                f"'{target.deployment_name}'",
                from_version=deployment.version,
                to_version=previous_version,
            )
        return snapshot

    def _deploy_to_kubernetes(
        self,
        manifest_path: str,
        environment_vars: dict[str, str],
        kubernetes_context: str | None = None,
        timeout: int | None = None,
    ) -> list[_KubernetesRollbackTarget]:
        """Deploy a manifest to Kubernetes and return its bound Deployment targets."""
        try:
            # Substitute environment variables in manifest
            with open(manifest_path) as f:
                manifest = f.read()

            for key, value in environment_vars.items():
                manifest = manifest.replace(f"${{{key}}}", value)
                manifest = manifest.replace(f"${key}", value)

            manifest_targets = self._extract_kubernetes_deployments(
                manifest,
                kubernetes_context=kubernetes_context,
            )
            cmd_timeout = self._bounded_k8s_timeout(timeout)
            pre_apply_snapshots = {
                target.resource_key: self._get_kubernetes_deployment_snapshot(
                    target,
                    timeout=cmd_timeout,
                )
                for target in manifest_targets
            }

            # Apply manifest
            with tempfile.NamedTemporaryFile(
                mode="w", suffix=".yaml", delete=False
            ) as f:
                f.write(manifest)
                temp_manifest = f.name

            try:
                result = subprocess.run(
                    [
                        *self._kubectl_base_command(
                            kubernetes_context=kubernetes_context
                        ),
                        "apply",
                        "-f",
                        temp_manifest,
                    ],
                    capture_output=True,
                    text=True,
                    timeout=cmd_timeout,
                )

                if result.returncode != 0:
                    detail = (result.stderr or result.stdout).strip()
                    raise RuntimeError(
                        f"Kubernetes deployment failed: "
                        f"{detail or f'exit code {result.returncode}'}"
                    )

                bound_targets = [
                    _KubernetesRollbackTarget(
                        deployment_name=target.deployment_name,
                        context=target.context,
                        namespace=target.namespace,
                        pre_apply=pre_apply_snapshots[target.resource_key],
                        post_apply=self._get_kubernetes_deployment_snapshot(
                            target,
                            timeout=cmd_timeout,
                        ),
                    )
                    for target in manifest_targets
                ]
                logger.info("Kubernetes deployment completed")
                return bound_targets
            finally:
                # Clean up temp file
                if os.path.exists(temp_manifest):
                    os.unlink(temp_manifest)

        except Exception as e:
            logger.error("Kubernetes deployment failed: %s", e)
            raise

    def _deploy_via_ssh(self, artifact_path: str, environment: Environment):
        """Deploy via SSH/rsync."""
        try:
            # Use rsync to deploy artifacts
            deploy_path = environment.variables.get("deploy_path", "/opt/app")
            remote_path = f"{environment.user}@{environment.host}:{deploy_path}"

            rsync_cmd = [
                "rsync",
                "-avz",
                "--delete",
                "-e",
                f"ssh -p {environment.port} -i {environment.key_path}"
                if environment.key_path
                else f"ssh -p {environment.port}",
                artifact_path,
                remote_path,
            ]

            result = subprocess.run(
                rsync_cmd,
                capture_output=True,
                text=True,
                timeout=300,
            )

            if result.returncode != 0:
                raise Exception(f"SSH deployment failed: {result.stderr}")

            logger.info("SSH deployment completed to %s", environment.host)

        except Exception as e:
            logger.error("SSH deployment failed: %s", e)
            raise

    def _execute_hooks(self, deployment: Deployment, hook_type: str):
        """Execute pre or post deployment hooks."""
        hooks = []
        if hook_type == "pre_deploy":
            hooks = deployment.environment.pre_deploy_hooks
        elif hook_type == "post_deploy":
            hooks = deployment.environment.post_deploy_hooks

        for hook in hooks:
            try:
                logger.info("Executing %s hook: %s", hook_type, hook)
                # Use environment variables from deployment
                env = os.environ.copy()
                env.update(deployment.environment.variables)
                env["DEPLOYMENT_VERSION"] = deployment.version

                # SECURITY: run simple hooks without a shell to prevent command
                # injection. Compound shell syntax (pipes, &&, redirection,
                # globbing) cannot be expressed as an argv, so fall back to
                # shell=True explicitly for those hooks only.
                _SHELL_METACHARS = set("|&;<>()$`\\\"'*?[]{}#~")
                try:
                    hook_argv = shlex.split(hook)
                except ValueError:
                    hook_argv = None
                if hook_argv and not (_SHELL_METACHARS & set(hook)):
                    result = subprocess.run(
                        hook_argv,
                        shell=False,
                        capture_output=True,
                        text=True,
                        cwd=os.getcwd(),
                        env=env,
                        timeout=300,
                    )
                else:
                    result = subprocess.run(
                        hook,
                        shell=True,  # nosec B602: compound shell hook fallback
                        capture_output=True,
                        text=True,
                        cwd=os.getcwd(),
                        env=env,
                        timeout=300,
                    )

                if result.returncode != 0:
                    logger.warning("Hook failed: %s - %s", hook, result.stderr)
                    deployment.logs.append(
                        f"Hook failed: {hook} (exit code {result.returncode})"
                    )
                else:
                    deployment.logs.append(f"Hook executed: {hook}")
                    logger.info("Hook successful: %s", hook)

            except Exception as e:
                logger.error("Hook execution failed: %s - %s", hook, e)
                deployment.logs.append(f"Hook execution failed: {hook} - {e}")

    def _perform_health_checks(self, deployment: Deployment) -> bool:
        """Perform health checks after deployment."""
        all_healthy = True

        if not deployment.environment.health_checks:
            logger.info("No health checks defined for environment")
            return True

        for check in deployment.environment.health_checks:
            try:
                check_type = check.get("type", "http")
                endpoint = check.get("endpoint", "")
                timeout = check.get("timeout", 30)

                logger.info("Performing %s health check on %s", check_type, endpoint)

                if check_type == "http":
                    healthy = self._check_http_health(endpoint, timeout)
                elif check_type == "tcp":
                    healthy = self._check_tcp_health(endpoint, timeout)
                else:
                    logger.warning("Unknown health check type: %s", check_type)
                    healthy = False

                if not healthy:
                    all_healthy = False
                    deployment.logs.append(f"Health check failed: {endpoint}")
                    logger.warning("Health check failed: %s", endpoint)
                else:
                    logger.info("Health check passed: %s", endpoint)

            except Exception as e:
                logger.error("Health check error: %s", e)
                all_healthy = False

        return all_healthy

    def _check_http_health(self, endpoint: str, timeout: int) -> bool:
        """Check HTTP endpoint health."""
        if not requests:
            logger.warning("Requests module not available, HTTP health check skipped")
            return False
        try:
            with requests.get(endpoint, timeout=timeout) as response:
                return 200 <= response.status_code < 400
        except Exception as e:
            logger.debug("HTTP health check failed for %s: %s", endpoint, e)
            return False

    def _check_tcp_health(self, endpoint: str, timeout: int) -> bool:
        """Check TCP endpoint health."""
        try:
            host, port = endpoint.split(":")
            sock = socket.create_connection((host, int(port)), timeout=timeout)
            sock.close()
            return True
        except Exception as e:
            logger.debug("TCP health check failed for %s: %s", endpoint, e)
            return False

    def _rollback_deployment(self, deployment: Deployment):
        """Rollback a failed deployment or raise ``RollbackError`` when unproven.

        Rollback succeeds only when:
        - ``deployment.previous_version`` is a non-blank version string,
        - ``deployment.strategy`` is ``"rolling"``, and
        - every Kubernetes target applied during ``deploy()`` has verified
          pre-apply and post-apply snapshots matching ``previous_version``,
          pinned ``kubectl rollout undo --to-revision=<pre>`` and
          ``kubectl rollout status --revision=<restored>`` succeed, and live
          post-status cluster state confirms the restored revision and template.

        Missing or blank ``previous_version``, missing providers, non-Kubernetes
        environments, unbound targets, unchanged rollouts, cluster drift, and
        ``blue_green`` / ``canary`` / custom strategies raise ``RollbackError``
        so ``deploy()`` records ``DeploymentStatus.FAILURE`` rather than
        claiming a restore occurred.
        """
        logger.info(
            "Rolling back deployment: %s (strategy: %s)",
            deployment.name,
            deployment.strategy,
        )

        try:
            if (
                not deployment.previous_version
                or not deployment.previous_version.strip()
            ):
                reason = (
                    f"Cannot roll back deployment '{deployment.name}': "
                    "previous_version is not set"
                )
                logger.warning("%s", reason)
                raise RollbackError(
                    reason,
                    from_version=deployment.version,
                    to_version=None,
                )

            # Implementation depends on deployment strategy
            if deployment.strategy == "rolling":
                self._rollback_rolling(deployment)
            elif deployment.strategy == "blue_green":
                self._rollback_blue_green(deployment)
            else:
                reason = (
                    f"Cannot roll back deployment '{deployment.name}': "
                    f"unsupported rollback strategy '{deployment.strategy}'"
                )
                logger.warning("%s", reason)
                raise RollbackError(
                    reason,
                    from_version=deployment.version,
                    to_version=deployment.previous_version.strip(),
                )

        except Exception as e:
            logger.error("Rollback failed: %s", e)
            raise

    def _resolve_kubernetes_rollback_targets(
        self, deployment: Deployment
    ) -> list[_KubernetesRollbackTarget]:
        """Return bound Kubernetes Deployment targets captured during ``deploy()``.

        Only production deployments that applied at least one Kubernetes
        ``Deployment`` manifest during ``deploy()`` have bound pre-/post-apply
        snapshots. Direct ``_rollback_deployment()`` calls without bound state,
        non-Kubernetes environments, and zero matching manifests return an
        empty list so an unrelated or unproven cluster workload is never undone.
        """
        if deployment.environment.type != EnvironmentType.PRODUCTION:
            return []
        if not (self.k8s_client or deployment.environment.kubernetes_context):
            return []
        return list(self._k8s_rollback_targets.get(deployment.name, []))

    def _rollback_rolling(self, deployment: Deployment):
        """Roll back a verified Kubernetes rolling deployment and confirm completion."""
        previous_version = (
            deployment.previous_version.strip() if deployment.previous_version else ""
        )
        if not previous_version:
            raise RollbackError(
                f"Cannot roll back deployment '{deployment.name}': "
                "previous_version is not set",
                from_version=deployment.version,
                to_version=None,
            )

        logger.info("Rolling back rolling deployment to version %s", previous_version)
        if deployment.environment.type != EnvironmentType.PRODUCTION:
            if self.docker_client:
                raise RollbackError(
                    f"Cannot roll back deployment '{deployment.name}': "
                    f"Docker rolling rollback is not supported for "
                    f"{deployment.environment.type.value} environment "
                    f"'{deployment.environment.name}'",
                    from_version=deployment.version,
                    to_version=previous_version,
                )
            raise RollbackError(
                f"Cannot roll back deployment '{deployment.name}': "
                f"rolling rollback is only supported for Kubernetes production deployments "
                f"(got {deployment.environment.type.value} environment "
                f"'{deployment.environment.name}')",
                from_version=deployment.version,
                to_version=previous_version,
            )

        has_k8s_provider = bool(
            self.k8s_client or deployment.environment.kubernetes_context
        )
        if not has_k8s_provider:
            if self.docker_client:
                raise RollbackError(
                    f"Cannot roll back deployment '{deployment.name}': "
                    "Docker rolling rollback is not supported",
                    from_version=deployment.version,
                    to_version=previous_version,
                )
            raise RollbackError(
                f"Cannot roll back deployment '{deployment.name}': "
                "no supported rollback provider is configured",
                from_version=deployment.version,
                to_version=previous_version,
            )

        targets = self._resolve_kubernetes_rollback_targets(deployment)
        if not targets:
            raise RollbackError(
                f"Cannot roll back deployment '{deployment.name}': "
                "no verified Kubernetes Deployment target was applied",
                from_version=deployment.version,
                to_version=previous_version,
            )

        cmd_timeout = self._bounded_k8s_timeout(deployment.timeout)
        validated_plans: list[_ValidatedRollbackPlan] = []
        for target in targets:
            pre_apply = target.pre_apply
            if (
                pre_apply is None
                or pre_apply.revision is None
                or pre_apply.revision < 1
                or not pre_apply.template_json
            ):
                raise RollbackError(
                    f"Cannot roll back Kubernetes deployment "
                    f"'{target.deployment_name}': no verified pre-apply revision "
                    "and template state was recorded",
                    from_version=deployment.version,
                    to_version=previous_version,
                )
            if not _snapshot_matches_version(pre_apply, previous_version):
                raise RollbackError(
                    f"Cannot roll back Kubernetes deployment "
                    f"'{target.deployment_name}': pre-apply revision "
                    f"{pre_apply.revision} does not match declared "
                    f"previous_version '{previous_version}'",
                    from_version=deployment.version,
                    to_version=previous_version,
                )
            post_apply = target.post_apply
            if (
                post_apply is None
                or post_apply.revision is None
                or post_apply.revision < 1
                or not post_apply.template_json
            ):
                raise RollbackError(
                    f"Cannot roll back Kubernetes deployment "
                    f"'{target.deployment_name}': no verified post-apply revision "
                    "and template state was recorded",
                    from_version=deployment.version,
                    to_version=previous_version,
                )
            if (
                post_apply.revision <= pre_apply.revision
                or post_apply.template_json == pre_apply.template_json
            ):
                raise RollbackError(
                    f"Cannot roll back Kubernetes deployment "
                    f"'{target.deployment_name}': forward apply did not advance "
                    f"revision or mutate spec.template (pre-apply revision "
                    f"{pre_apply.revision}, post-apply revision {post_apply.revision})",
                    from_version=deployment.version,
                    to_version=previous_version,
                )

            live_before_undo = self._require_kubernetes_deployment_snapshot(
                target,
                deployment=deployment,
                previous_version=previous_version,
                timeout=cmd_timeout,
                stage="pre-undo",
            )
            if (
                live_before_undo.revision != post_apply.revision
                or live_before_undo.template_json != post_apply.template_json
                or (
                    live_before_undo.generation is not None
                    and post_apply.generation is not None
                    and live_before_undo.generation != post_apply.generation
                )
            ):
                raise RollbackError(
                    f"Cannot roll back Kubernetes deployment "
                    f"'{target.deployment_name}': live cluster state drifted "
                    f"after apply (expected revision {post_apply.revision}, "
                    f"observed revision {live_before_undo.revision})",
                    from_version=deployment.version,
                    to_version=previous_version,
                )

            validated_plans.append(
                _ValidatedRollbackPlan(
                    target=target,
                    pre_apply=pre_apply,
                    pre_revision=pre_apply.revision,
                    pre_template_json=pre_apply.template_json,
                    post_apply=post_apply,
                    post_revision=post_apply.revision,
                )
            )

        for plan in reversed(validated_plans):
            target = plan.target
            base_cmd = self._kubectl_base_command(
                kubernetes_context=target.context,
                namespace=target.namespace,
            )
            undo_cmd = [
                *base_cmd,
                "rollout",
                "undo",
                f"deployment/{target.deployment_name}",
                f"--to-revision={plan.pre_revision}",
            ]
            try:
                undo_result = subprocess.run(
                    undo_cmd,
                    capture_output=True,
                    text=True,
                    timeout=cmd_timeout,
                )
            except Exception as e:
                logger.error("K8s rolling rollback failed: %s", e)
                raise RollbackError(
                    f"Kubernetes rollout undo failed for deployment '{target.deployment_name}': {e}",
                    from_version=deployment.version,
                    to_version=previous_version,
                ) from e
            if undo_result.returncode != 0:
                detail = (undo_result.stderr or undo_result.stdout).strip()
                raise RollbackError(
                    f"Kubernetes rollout undo failed for deployment '{target.deployment_name}': "
                    f"{detail or f'exit code {undo_result.returncode}'}",
                    from_version=deployment.version,
                    to_version=previous_version,
                )

            post_undo = self._require_kubernetes_deployment_snapshot(
                target,
                deployment=deployment,
                previous_version=previous_version,
                timeout=cmd_timeout,
                stage="post-undo",
            )
            if (
                post_undo.template_json != plan.pre_template_json
                or not _snapshot_matches_version(post_undo, previous_version)
            ):
                raise RollbackError(
                    f"Kubernetes rollout undo did not restore expected spec.template "
                    f"for deployment '{target.deployment_name}' "
                    f"(expected previous_version '{previous_version}', "
                    f"target revision {plan.pre_revision})",
                    from_version=deployment.version,
                    to_version=previous_version,
                )
            if plan.post_apply.generation is not None and (
                post_undo.generation is None
                or post_undo.generation <= plan.post_apply.generation
            ):
                raise RollbackError(
                    f"Kubernetes rollout undo did not advance metadata.generation "
                    f"for deployment '{target.deployment_name}' "
                    f"(post-apply generation {plan.post_apply.generation}, "
                    f"post-undo generation {post_undo.generation})",
                    from_version=deployment.version,
                    to_version=previous_version,
                )
            if (
                post_undo.revision is not None
                and post_undo.revision > plan.post_revision
            ):
                expected_rollout_revision = post_undo.revision
            elif post_undo.revision == plan.post_revision:
                expected_rollout_revision = plan.post_revision + 1
            else:
                raise RollbackError(
                    f"Kubernetes rollout undo produced unexpected revision "
                    f"{post_undo.revision} for deployment '{target.deployment_name}' "
                    f"(post-apply revision was {plan.post_revision})",
                    from_version=deployment.version,
                    to_version=previous_version,
                )

            status_cmd = [
                *base_cmd,
                "rollout",
                "status",
                f"deployment/{target.deployment_name}",
                f"--revision={expected_rollout_revision}",
                f"--timeout={cmd_timeout}s",
            ]
            try:
                status_result = subprocess.run(
                    status_cmd,
                    capture_output=True,
                    text=True,
                    timeout=cmd_timeout,
                )
            except Exception as e:
                logger.error("K8s rollout status confirmation failed: %s", e)
                raise RollbackError(
                    f"Kubernetes rollout confirmation failed for deployment '{target.deployment_name}': {e}",
                    from_version=deployment.version,
                    to_version=previous_version,
                ) from e
            if status_result.returncode != 0:
                detail = (status_result.stderr or status_result.stdout).strip()
                raise RollbackError(
                    f"Kubernetes rollout confirmation failed for deployment '{target.deployment_name}': "
                    f"{detail or f'exit code {status_result.returncode}'}",
                    from_version=deployment.version,
                    to_version=previous_version,
                )

            final_state = self._require_kubernetes_deployment_snapshot(
                target,
                deployment=deployment,
                previous_version=previous_version,
                timeout=cmd_timeout,
                stage="post-status",
            )
            if (
                final_state.revision is None
                or final_state.revision != expected_rollout_revision
                or final_state.revision <= plan.post_revision
            ):
                raise RollbackError(
                    f"Kubernetes rollout confirmation finished on unexpected revision "
                    f"{final_state.revision} for deployment '{target.deployment_name}' "
                    f"(expected revision {expected_rollout_revision})",
                    from_version=deployment.version,
                    to_version=previous_version,
                )
            if plan.post_apply.generation is not None and (
                final_state.generation is None
                or final_state.generation <= plan.post_apply.generation
            ):
                raise RollbackError(
                    f"Kubernetes rollout confirmation did not preserve advanced "
                    f"metadata.generation for deployment '{target.deployment_name}' "
                    f"(post-apply generation {plan.post_apply.generation}, "
                    f"final generation {final_state.generation})",
                    from_version=deployment.version,
                    to_version=previous_version,
                )
            if (
                final_state.generation is not None
                and final_state.observed_generation is not None
                and final_state.observed_generation < final_state.generation
            ):
                raise RollbackError(
                    f"Kubernetes rollout controller has not observed latest generation "
                    f"for deployment '{target.deployment_name}' "
                    f"(generation {final_state.generation}, "
                    f"observedGeneration {final_state.observed_generation})",
                    from_version=deployment.version,
                    to_version=previous_version,
                )
            if (
                final_state.template_json != plan.pre_template_json
                or not _snapshot_matches_version(final_state, previous_version)
            ):
                raise RollbackError(
                    f"Kubernetes deployment '{target.deployment_name}' drifted from "
                    f"expected restored template after rollout confirmation "
                    f"(expected previous_version '{previous_version}')",
                    from_version=deployment.version,
                    to_version=previous_version,
                )
            if (
                final_state.unavailable_replicas is not None
                and final_state.unavailable_replicas > 0
            ):
                raise RollbackError(
                    f"Kubernetes deployment '{target.deployment_name}' still has "
                    f"unavailable replicas after rollback "
                    f"(unavailableReplicas={final_state.unavailable_replicas})",
                    from_version=deployment.version,
                    to_version=previous_version,
                )
            expected_replicas = max(
                (
                    count
                    for count in (final_state.spec_replicas, final_state.replicas)
                    if count is not None
                ),
                default=0,
            )
            if expected_replicas > 0:
                for replica_field, replica_count in (
                    ("updatedReplicas", final_state.updated_replicas),
                    ("availableReplicas", final_state.available_replicas),
                ):
                    if replica_count is None or replica_count < expected_replicas:
                        raise RollbackError(
                            f"Kubernetes deployment '{target.deployment_name}' is not "
                            f"fully rolled out after rollback ({replica_field}="
                            f"{replica_count if replica_count is not None else 0} "
                            f"< replicas={expected_replicas})",
                            from_version=deployment.version,
                            to_version=previous_version,
                        )
                if (
                    final_state.ready_replicas is not None
                    and final_state.ready_replicas < expected_replicas
                ):
                    raise RollbackError(
                        f"Kubernetes deployment '{target.deployment_name}' is not "
                        f"fully rolled out after rollback (readyReplicas="
                        f"{final_state.ready_replicas} < replicas={expected_replicas})",
                        from_version=deployment.version,
                        to_version=previous_version,
                    )

            deployment.logs.append(
                f"Rolled back Kubernetes deployment '{target.deployment_name}' "
                f"to version {previous_version} "
                f"(target revision {plan.pre_revision}, "
                f"confirmed revision {final_state.revision})"
            )

    def _rollback_blue_green(self, deployment: Deployment):
        """Reject blue-green rollback explicitly until a real traffic-switch backend exists."""
        logger.warning(
            "Blue-green rollback is not supported for deployment %s (previous_version=%s)",
            deployment.name,
            deployment.previous_version,
        )
        raise RollbackError(
            f"Cannot roll back deployment '{deployment.name}': "
            "blue_green rollback is not supported",
            from_version=deployment.version,
            to_version=deployment.previous_version,
        )

    def get_deployment_status(self, deployment_name: str) -> Deployment | None:
        """Get current status of a deployment."""
        return self.deployments.get(deployment_name)

    def list_deployments(self) -> list[Deployment]:
        """list all deployments."""
        return list(self.deployments.values())

    def cancel_deployment(self, deployment_name: str) -> bool:
        """
        Cancel a running deployment.

        Args:
            deployment_name: Name of the deployment to cancel

        Returns:
            bool: True if cancellation successful
        """
        if deployment_name not in self.deployments:
            return False

        deployment = self.deployments[deployment_name]
        if deployment.status == DeploymentStatus.RUNNING:
            deployment.status = DeploymentStatus.CANCELLED
            logger.info("Cancelled deployment: %s", deployment_name)
            return True

        return False


# Convenience functions
def manage_deployments(config_path: str | None = None) -> DeploymentOrchestrator:
    """
    Convenience function to create deployment orchestrator.

    Args:
        config_path: Path to deployment configuration file

    Returns:
        DeploymentOrchestrator: Configured orchestrator
    """
    return DeploymentOrchestrator(config_path)
