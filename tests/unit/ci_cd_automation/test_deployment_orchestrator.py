"""Comprehensive unit tests for ci_cd_automation.deployment_orchestrator.

Tests cover: DeploymentStatus enum, EnvironmentType enum, Environment dataclass,
Deployment dataclass, DeploymentOrchestrator constructor, config loading from
JSON/YAML, create_deployment, deploy lifecycle, rollback logic, health checks,
cancel_deployment, list_deployments, get_deployment_status, hooks execution,
and the manage_deployments convenience function.

Zero-mock policy: all tests use real objects and tmp_path for filesystem.
"""

import json
import os
import stat
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
import yaml

from codomyrmex.ci_cd_automation.deployment_orchestrator import (
    Deployment,
    DeploymentOrchestrator,
    DeploymentStatus,
    Environment,
    EnvironmentType,
    _extract_image_tag,
    _KubernetesDeploymentSnapshot,
    _snapshot_matches_version,
    manage_deployments,
)
from codomyrmex.ci_cd_automation.exceptions import RollbackError

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_env(
    name: str = "dev",
    env_type: EnvironmentType = EnvironmentType.DEVELOPMENT,
    host: str = "localhost",
    **kwargs,
) -> Environment:
    """Build a minimal Environment for testing."""
    return Environment(name=name, type=env_type, host=host, **kwargs)


def _write_json_config(path, environments=None):
    """Write a JSON deployment config to *path*."""
    config = {"environments": environments or []}
    with open(path, "w") as f:
        json.dump(config, f)


def _write_yaml_config(path, environments=None):
    """Write a YAML deployment config to *path*."""
    config = {"environments": environments or []}
    with open(path, "w") as f:
        yaml.dump(config, f)


def _env_dict(
    name="dev",
    env_type="development",
    host="localhost",
    port=22,
    **extra,
) -> dict:
    """Return an environment dict suitable for config files."""
    d = {"name": name, "type": env_type, "host": host, "port": port}
    d.update(extra)
    return d


def _orchestrator_with_env(
    tmp_path, env_name="staging", env_type="staging", host="stage.example.com"
):
    """Create an orchestrator whose config contains one environment."""
    config_path = str(tmp_path / "deploy.json")
    _write_json_config(config_path, [_env_dict(env_name, env_type, host)])
    return DeploymentOrchestrator(config_path=config_path)


_LOCAL_KUBECTL_SCRIPT = r"""import json
import os
import sys
from pathlib import Path

import yaml

STATE_DIR = Path(os.environ["CODOMYRMEX_TEST_K8S_STATE_DIR"])
CALLS_LOG = STATE_DIR / "calls.jsonl"
DEPLOYMENTS_FILE = STATE_DIR / "deployments.json"
FAIL_CONFIG = STATE_DIR / "fail_config.json"


def _load_json(path: Path, default):
    if not path.exists():
        return default
    return json.loads(path.read_text(encoding="utf-8"))


def _save_json(path: Path, data) -> None:
    path.write_text(json.dumps(data, indent=2, sort_keys=True), encoding="utf-8")


def _record_call(argv: list[str]) -> None:
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    with CALLS_LOG.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(argv) + "\n")


def _parse_flags(args: list[str]) -> tuple[str | None, str, list[str]]:
    context = None
    namespace = "default"
    rest: list[str] = []
    i = 0
    while i < len(args):
        tok = args[i]
        if tok == "--context" and i + 1 < len(args):
            context = args[i + 1]
            i += 2
        elif tok.startswith("--context="):
            context = tok.split("=", 1)[1]
            i += 1
        elif tok in ("-n", "--namespace") and i + 1 < len(args):
            namespace = args[i + 1]
            i += 2
        elif tok.startswith("--namespace="):
            namespace = tok.split("=", 1)[1]
            i += 1
        else:
            rest.append(tok)
            i += 1
    return context, namespace, rest


def _resource_key(context: str | None, namespace: str, name: str) -> str:
    return f"{context or ''}/{namespace}/{name}"


def _parse_deployment_target(rest: list[str], start_idx: int) -> str | None:
    if len(rest) <= start_idx:
        return None
    target = rest[start_idx]
    if target.startswith("deployment/"):
        return target.split("/", 1)[1]
    if target == "deployment" and len(rest) > start_idx + 1:
        return rest[start_idx + 1]
    return None


def _parse_int_option(rest: list[str], flag: str) -> int | None:
    prefix = f"{flag}="
    i = 0
    while i < len(rest):
        tok = rest[i]
        if tok.startswith(prefix):
            return int(tok[len(prefix) :])
        if tok == flag and i + 1 < len(rest):
            return int(rest[i + 1])
        i += 1
    return None


def _canonical_template(template: dict) -> str:
    cleaned = dict(template)
    meta = cleaned.get("metadata")
    if isinstance(meta, dict):
        labels = meta.get("labels")
        if isinstance(labels, dict) and "pod-template-hash" in labels:
            new_labels = {k: v for k, v in labels.items() if k != "pod-template-hash"}
            new_meta = dict(meta)
            if new_labels:
                new_meta["labels"] = new_labels
            else:
                new_meta.pop("labels", None)
            if new_meta:
                cleaned["metadata"] = new_meta
            else:
                cleaned.pop("metadata", None)
    return json.dumps(cleaned, sort_keys=True, separators=(",", ":"))


def _build_deployment_json(state: dict) -> dict:
    metadata = {
        "name": state["name"],
        "namespace": state["namespace"],
        "generation": state["generation"],
        "annotations": {
            "deployment.kubernetes.io/revision": str(state["revision"]),
        },
    }
    if state.get("deployment_labels"):
        metadata["labels"] = state["deployment_labels"]
    status = {
        "observedGeneration": state["observed_generation"],
    }
    for state_key, json_key in (
        ("status_replicas", "replicas"),
        ("updated_replicas", "updatedReplicas"),
        ("ready_replicas", "readyReplicas"),
        ("available_replicas", "availableReplicas"),
        ("unavailable_replicas", "unavailableReplicas"),
    ):
        val = (
            state.get("status_replicas", state["replicas"])
            if state_key == "status_replicas"
            else state.get(state_key)
        )
        if val is not None and int(val) > 0:
            status[json_key] = int(val)
    return {
        "apiVersion": "apps/v1",
        "kind": "Deployment",
        "metadata": metadata,
        "spec": {
            "replicas": state["replicas"],
            "template": state["template"],
        },
        "status": status,
    }


def _apply_drift(state: dict, drift_cfg) -> None:
    if isinstance(drift_cfg, dict):
        new_template = None
        if "template" in drift_cfg:
            new_template = drift_cfg["template"]
        elif "image" in drift_cfg:
            new_template = {
                "spec": {
                    "containers": [
                        {"name": state["name"], "image": drift_cfg["image"]}
                    ]
                }
            }
        if new_template is not None:
            new_rev = int(drift_cfg.get("revision", int(state["max_revision"]) + 1))
            state["max_revision"] = max(int(state["max_revision"]), new_rev)
            state["revision"] = new_rev
            state["generation"] = int(
                drift_cfg.get("generation", int(state["generation"]) + 1)
            )
            state["observed_generation"] = int(
                drift_cfg.get("observed_generation", state["generation"])
            )
            state["template"] = new_template
            state["history"][str(new_rev)] = new_template
        else:
            for field in (
                "revision",
                "generation",
                "observed_generation",
                "replicas",
            ):
                if field in drift_cfg and drift_cfg[field] is not None:
                    state[field] = int(drift_cfg[field])
            if "revision" in drift_cfg and drift_cfg["revision"] is not None:
                state["max_revision"] = max(
                    int(state["max_revision"]), int(drift_cfg["revision"])
                )
        for field in (
            "status_replicas",
            "updated_replicas",
            "ready_replicas",
            "available_replicas",
            "unavailable_replicas",
        ):
            if field in drift_cfg:
                val = drift_cfg[field]
                state[field] = None if val is None else int(val)
        return

    drift_image = (
        drift_cfg
        if isinstance(drift_cfg, str)
        else f"registry.local/{state['name']}:drifted"
    )
    new_template = {
        "spec": {"containers": [{"name": state["name"], "image": drift_image}]}
    }
    new_rev = int(state["max_revision"]) + 1
    state["max_revision"] = new_rev
    state["revision"] = new_rev
    state["generation"] = int(state["generation"]) + 1
    state["observed_generation"] = state["generation"]
    state["template"] = new_template
    state["history"][str(new_rev)] = new_template


def main() -> int:
    argv = sys.argv[1:]
    _record_call(argv)
    context, namespace, rest = _parse_flags(argv)
    fail_cfg = _load_json(FAIL_CONFIG, {})
    deployments = _load_json(DEPLOYMENTS_FILE, {})

    if len(rest) >= 2 and rest[0] == "get":
        name = _parse_deployment_target(rest, 1)
        wants_json = (
            ("-o" in rest and "json" in rest)
            or "-o=json" in rest
            or "--output=json" in rest
        )
        if not name or not wants_json:
            sys.stderr.write(f"unsupported get invocation: {rest}\n")
            return 2
        key = _resource_key(context, namespace, name)
        state = deployments.get(key)
        if not state:
            sys.stderr.write(
                f'Error from server (NotFound): deployments.apps "{name}" not found\n'
            )
            return 1
        payload = _build_deployment_json(state)
        if state.get("pending_drift_after_apply") is not None:
            _apply_drift(state, state.pop("pending_drift_after_apply"))
            deployments[key] = state
            _save_json(DEPLOYMENTS_FILE, deployments)
        sys.stdout.write(json.dumps(payload) + "\n")
        return 0

    if len(rest) >= 3 and rest[0] == "apply" and rest[1] == "-f":
        if fail_cfg.get("apply_error"):
            sys.stderr.write(fail_cfg["apply_error"] + "\n")
            return 1
        manifest_path = Path(rest[2])
        if not manifest_path.is_file():
            sys.stderr.write(f"manifest not found: {manifest_path}\n")
            return 1
        docs = list(yaml.safe_load_all(manifest_path.read_text(encoding="utf-8")))
        for doc in docs:
            if not isinstance(doc, dict) or doc.get("kind") != "Deployment":
                continue
            meta = doc.get("metadata") or {}
            name = meta.get("name")
            if not name:
                continue
            doc_ns = meta.get("namespace") or namespace
            spec = doc.get("spec") or {}
            replicas = int(spec.get("replicas", 2))
            template = spec.get("template") or {}
            key = _resource_key(context, doc_ns, name)
            state = deployments.get(key)
            if state is None:
                state = {
                    "name": name,
                    "namespace": doc_ns,
                    "replicas": replicas,
                    "revision": 1,
                    "max_revision": 1,
                    "generation": 1,
                    "observed_generation": 1,
                    "updated_replicas": replicas,
                    "ready_replicas": replicas,
                    "available_replicas": replicas,
                    "template": template,
                    "history": {"1": template},
                    "pending_revision": None,
                }
            elif _canonical_template(template) != _canonical_template(state["template"]):
                new_rev = int(state["max_revision"]) + 1
                state["max_revision"] = new_rev
                state["revision"] = new_rev
                state["generation"] = int(state["generation"]) + 1
                state["observed_generation"] = state["generation"]
                state["replicas"] = replicas
                state["updated_replicas"] = replicas
                state["ready_replicas"] = replicas
                state["available_replicas"] = replicas
                state["template"] = template
                state["history"][str(new_rev)] = template
                state["pending_revision"] = None
            if isinstance(meta.get("labels"), dict):
                state["deployment_labels"] = dict(meta["labels"])
            if fail_cfg.get("drift_after_apply") is not None:
                state["pending_drift_after_apply"] = fail_cfg["drift_after_apply"]
            deployments[key] = state
        _save_json(DEPLOYMENTS_FILE, deployments)
        sys.stdout.write("manifest applied\n")
        return 0

    if len(rest) >= 3 and rest[0] == "rollout" and rest[1] == "undo":
        name = _parse_deployment_target(rest, 2)
        if not name:
            sys.stderr.write(f"unsupported rollout undo target: {rest}\n")
            return 2
        if fail_cfg.get("undo_error"):
            sys.stderr.write(fail_cfg["undo_error"] + "\n")
            return 1
        key = _resource_key(context, namespace, name)
        state = deployments.get(key)
        if not state:
            sys.stderr.write(f"deployment {key} not found\n")
            return 1
        try:
            to_revision = _parse_int_option(rest, "--to-revision")
        except ValueError as exc:
            sys.stderr.write(f"invalid --to-revision value: {exc}\n")
            return 2
        if fail_cfg.get("undo_noop"):
            sys.stdout.write(f"deployment.apps/{name} rolled back\n")
            return 0

        if fail_cfg.get("undo_wrong_revision") is not None:
            wrong_cfg = fail_cfg["undo_wrong_revision"]
            if isinstance(wrong_cfg, bool):
                wrong_template = {
                    "spec": {
                        "containers": [
                            {"name": name, "image": f"registry.local/{name}:wrong-rev"}
                        ]
                    }
                }
            elif isinstance(wrong_cfg, int):
                wrong_template = state["history"].get(str(wrong_cfg))
                if wrong_template is None:
                    sys.stderr.write(
                        f"configured wrong revision {wrong_cfg} not found\n"
                    )
                    return 1
            elif isinstance(wrong_cfg, str):
                wrong_template = state["history"].get(
                    wrong_cfg,
                    {"spec": {"containers": [{"name": name, "image": wrong_cfg}]}},
                )
            else:
                wrong_template = wrong_cfg
            new_rev = int(state["max_revision"]) + 1
            state["max_revision"] = new_rev
            state["revision"] = new_rev
            state["generation"] = int(state["generation"]) + 1
            state["observed_generation"] = state["generation"]
            state["template"] = wrong_template
            state["history"][str(new_rev)] = wrong_template
            state["pending_revision"] = None
            deployments[key] = state
            _save_json(DEPLOYMENTS_FILE, deployments)
            sys.stdout.write(f"deployment.apps/{name} rolled back\n")
            return 0

        history = state.get("history", {})
        if to_revision is not None and to_revision > 0:
            restored_template = history.get(str(to_revision))
            if restored_template is None:
                sys.stderr.write(
                    f"error: unable to find specified revision {to_revision} in history\n"
                )
                return 1
        else:
            prior_revs = sorted(
                int(r) for r in history if int(r) < int(state["revision"])
            )
            if not prior_revs:
                sys.stderr.write(f"no previous revision available for {key}\n")
                return 1
            restored_template = history[str(prior_revs[-1])]

        new_rev = int(state["max_revision"]) + 1
        state["max_revision"] = new_rev
        state["generation"] = int(state["generation"]) + 1
        state["template"] = restored_template
        state["history"][str(new_rev)] = restored_template
        if fail_cfg.get("async_revision_bump"):
            state["pending_revision"] = new_rev
        else:
            state["revision"] = new_rev
            state["observed_generation"] = state["generation"]
            state["pending_revision"] = None
        deployments[key] = state
        _save_json(DEPLOYMENTS_FILE, deployments)
        sys.stdout.write(f"deployment.apps/{name} rolled back\n")
        return 0

    if len(rest) >= 3 and rest[0] == "rollout" and rest[1] == "status":
        name = _parse_deployment_target(rest, 2)
        if not name:
            sys.stderr.write(f"unsupported rollout status target: {rest}\n")
            return 2
        if fail_cfg.get("status_error"):
            sys.stderr.write(fail_cfg["status_error"] + "\n")
            return 1
        key = _resource_key(context, namespace, name)
        state = deployments.get(key)
        if not state:
            sys.stderr.write(f"deployment {key} not found\n")
            return 1
        try:
            requested_revision = _parse_int_option(rest, "--revision")
        except ValueError as exc:
            sys.stderr.write(f"invalid --revision value: {exc}\n")
            return 2
        if state.get("pending_revision") is not None:
            state["revision"] = int(state["pending_revision"])
            state["observed_generation"] = int(state["generation"])
            state["pending_revision"] = None
            deployments[key] = state
            _save_json(DEPLOYMENTS_FILE, deployments)
        if requested_revision is not None and requested_revision > 0:
            if int(state["revision"]) != requested_revision:
                sys.stderr.write(
                    f'error: deployment "{name}" is at revision {state["revision"]}, '
                    f"not {requested_revision}\n"
                )
                return 1
        if int(state["observed_generation"]) < int(state["generation"]):
            sys.stderr.write(
                f'Waiting for deployment "{name}" spec update to be observed...\n'
            )
            return 1
        if fail_cfg.get("drift_after_status") is not None:
            _apply_drift(state, fail_cfg["drift_after_status"])
            deployments[key] = state
            _save_json(DEPLOYMENTS_FILE, deployments)
        sys.stdout.write(f'deployment "{name}" successfully rolled out\n')
        return 0

    sys.stderr.write(f"unsupported kubectl invocation: {argv}\n")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
"""


def _install_local_kubectl(tmp_path: Path) -> Path:
    """Install a stateful local ``kubectl`` executable for subprocess tests.

    The script persists realistic Kubernetes ``Deployment`` JSON state and
    monotonic revision history to ``CODOMYRMEX_TEST_K8S_STATE_DIR/deployments.json``,
    logs every invocation to ``calls.jsonl``, serves ``get deployment/<name> -o json``,
    handles ``apply -f`` template change detection, enforces pinned
    ``rollout undo --to-revision=<N>`` and ``rollout status --revision=<R>``,
    and supports file-configured faults in ``fail_config.json``.
    """
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir(exist_ok=True)
    kubectl_path = bin_dir / "kubectl"
    script = f"#!{sys.executable}\n{_LOCAL_KUBECTL_SCRIPT}"
    kubectl_path.write_text(script, encoding="utf-8")
    kubectl_path.chmod(
        kubectl_path.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH
    )
    return bin_dir


def _build_seeded_deployment_state(
    resource_key: str,
    spec: list[str | dict[str, Any]] | dict[str, Any],
) -> dict[str, Any]:
    """Convert a revision shorthand list or full state dict into cluster JSON state."""
    parts = resource_key.split("/", 2)
    namespace = parts[1] if len(parts) == 3 and parts[1] else "default"
    name = parts[2] if len(parts) == 3 else resource_key
    if isinstance(spec, dict):
        state = dict(spec)
        state.setdefault("name", name)
        state.setdefault("namespace", namespace)
        replicas = int(state.get("replicas", 2))
        state["replicas"] = replicas
        history = state.get("history")
        if not isinstance(history, dict) or not history:
            rev = int(state.get("revision", 1))
            template = state.get("template") or {
                "spec": {"containers": [{"name": name, "image": "unknown"}]}
            }
            history = {str(rev): template}
            state["history"] = history
            state["template"] = template
        max_rev = max(int(k) for k in history)
        revision = int(state.get("revision", max_rev))
        generation = int(state.get("generation", revision))
        state["revision"] = revision
        state["max_revision"] = int(state.get("max_revision", max_rev))
        state["generation"] = generation
        state["observed_generation"] = int(state.get("observed_generation", generation))
        state.setdefault("updated_replicas", replicas)
        state.setdefault("ready_replicas", replicas)
        state.setdefault("available_replicas", replicas)
        state.setdefault("template", history[str(revision)])
        state.setdefault("pending_revision", None)
        return state

    history: dict[str, dict[str, Any]] = {}
    for rev_idx, entry in enumerate(spec, start=1):
        if isinstance(entry, str):
            template: dict[str, Any] = {
                "spec": {"containers": [{"name": name, "image": entry}]}
            }
        else:
            template = entry
        history[str(rev_idx)] = template
    latest_rev = len(spec)
    return {
        "name": name,
        "namespace": namespace,
        "replicas": 2,
        "revision": latest_rev,
        "max_revision": latest_rev,
        "generation": latest_rev,
        "observed_generation": latest_rev,
        "updated_replicas": 2,
        "ready_replicas": 2,
        "available_replicas": 2,
        "template": history[str(latest_rev)],
        "history": history,
        "pending_revision": None,
    }


def _seed_k8s_state(
    state_dir: Path,
    deployments: dict[str, list[str | dict[str, Any]] | dict[str, Any]],
    fail_config: dict[str, Any] | None = None,
) -> None:
    """Persist initial cluster deployment revisions and optional failure triggers."""
    state_dir.mkdir(parents=True, exist_ok=True)
    serialized = {
        key: _build_seeded_deployment_state(key, value)
        for key, value in deployments.items()
        if not (isinstance(value, list) and len(value) == 0)
    }
    (state_dir / "deployments.json").write_text(
        json.dumps(serialized, indent=2, sort_keys=True),
        encoding="utf-8",
    )
    if fail_config:
        (state_dir / "fail_config.json").write_text(
            json.dumps(fail_config, indent=2, sort_keys=True),
            encoding="utf-8",
        )


def _read_kubectl_calls(state_dir: Path) -> list[list[str]]:
    """Read recorded ``kubectl`` argv lists from the local fixture log."""
    calls_path = state_dir / "calls.jsonl"
    if not calls_path.exists():
        return []
    return [
        json.loads(line)
        for line in calls_path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def _write_k8s_deployment_manifest(
    path: Path,
    name: str = "payments-api",
    namespace: str | None = "payments",
    image: str = "registry.local/payments:${IMAGE_TAG}",
    template_labels: dict[str, str] | None = None,
    deployment_labels: dict[str, str] | None = None,
    replicas: int = 2,
) -> str:
    """Write a Kubernetes ``Deployment`` YAML manifest to *path*."""
    metadata: dict[str, Any] = {"name": name}
    if namespace:
        metadata["namespace"] = namespace
    if deployment_labels:
        metadata["labels"] = dict(deployment_labels)
    template: dict[str, Any] = {
        "spec": {
            "containers": [
                {"name": name, "image": image},
            ]
        }
    }
    if template_labels:
        template["metadata"] = {"labels": dict(template_labels)}
    doc = {
        "apiVersion": "apps/v1",
        "kind": "Deployment",
        "metadata": metadata,
        "spec": {
            "replicas": replicas,
            "template": template,
        },
    }
    path.write_text(yaml.safe_dump(doc), encoding="utf-8")
    return str(path)


def _setup_prod_k8s_env(
    tmp_path: Path,
    monkeypatch,
    deployments: dict[str, list[str | dict[str, Any]] | dict[str, Any]],
    *,
    fail_config: dict[str, Any] | None = None,
    variables: dict[str, str] | None = None,
    health_checks: list[dict[str, Any]] | None = None,
    kubernetes_context: str = "prod-ctx",
) -> tuple[DeploymentOrchestrator, Path]:
    """Install local kubectl, seed cluster state, and create a production orchestrator."""
    bin_dir = _install_local_kubectl(tmp_path)
    state_dir = tmp_path / "k8s_state"
    _seed_k8s_state(state_dir, deployments, fail_config=fail_config)
    monkeypatch.setenv("PATH", f"{bin_dir}{os.pathsep}{os.environ.get('PATH', '')}")
    monkeypatch.setenv("CODOMYRMEX_TEST_K8S_STATE_DIR", str(state_dir))

    config_path = str(tmp_path / "deploy.json")
    envs = [
        _env_dict(
            "prod",
            "production",
            "prod.local",
            kubernetes_context=kubernetes_context,
            variables=variables if variables is not None else {"IMAGE_TAG": "2.0"},
            health_checks=(
                health_checks
                if health_checks is not None
                else [{"type": "tcp", "endpoint": "127.0.0.1:1", "timeout": 1}]
            ),
        )
    ]
    _write_json_config(config_path, envs)
    return DeploymentOrchestrator(config_path=config_path), state_dir


# ---------------------------------------------------------------------------
# Enum tests
# ---------------------------------------------------------------------------


@pytest.mark.unit
class TestDeploymentStatusEnum:
    """Verify DeploymentStatus enum members and values."""

    def test_all_members_present(self):
        expected = {
            "PENDING",
            "RUNNING",
            "SUCCESS",
            "FAILURE",
            "ROLLED_BACK",
            "CANCELLED",
            "IN_PROGRESS",
            "DEPLOYED",
            "ROLLING_BACK",
            "FAILED",
        }
        assert set(DeploymentStatus.__members__.keys()) == expected

    def test_values_are_lowercase_strings(self):
        for member in DeploymentStatus:
            assert member.value == member.name.lower()


@pytest.mark.unit
class TestEnvironmentTypeEnum:
    """Verify EnvironmentType enum members and values."""

    def test_all_members_present(self):
        expected = {"DEVELOPMENT", "STAGING", "PRODUCTION", "TESTING"}
        assert set(EnvironmentType.__members__.keys()) == expected

    def test_values_are_lowercase(self):
        for member in EnvironmentType:
            assert member.value == member.name.lower()


# ---------------------------------------------------------------------------
# Environment dataclass tests
# ---------------------------------------------------------------------------


@pytest.mark.unit
class TestEnvironmentDataclass:
    """Tests for the Environment dataclass."""

    def test_minimal_construction(self):
        env = _make_env()
        assert env.name == "dev"
        assert env.type == EnvironmentType.DEVELOPMENT
        assert env.host == "localhost"
        assert env.port == 22
        assert env.user == "deploy"
        assert env.key_path is None
        assert env.docker_registry is None
        assert env.kubernetes_context is None
        assert env.variables == {}
        assert env.pre_deploy_hooks == []
        assert env.post_deploy_hooks == []
        assert env.health_checks == []

    def test_full_construction(self):
        env = Environment(
            name="prod",
            type=EnvironmentType.PRODUCTION,
            host="prod.example.com",
            port=2222,
            user="admin",
            key_path="/keys/prod.pem",
            docker_registry="registry.example.com",
            kubernetes_context="prod-cluster",
            variables={"APP_ENV": "production"},
            pre_deploy_hooks=["echo pre"],
            post_deploy_hooks=["echo post"],
            health_checks=[{"type": "http", "endpoint": "http://prod/health"}],
        )
        assert env.port == 2222
        assert env.user == "admin"
        assert env.variables["APP_ENV"] == "production"

    def test_to_dict_round_trip(self):
        env = _make_env(variables={"KEY": "val"})
        d = env.to_dict()
        assert d["name"] == "dev"
        assert d["type"] == "development"
        assert d["host"] == "localhost"
        assert d["port"] == 22
        assert d["variables"] == {"KEY": "val"}

    def test_to_dict_contains_all_fields(self):
        env = _make_env()
        d = env.to_dict()
        expected_keys = {
            "name",
            "type",
            "host",
            "port",
            "user",
            "key_path",
            "docker_registry",
            "kubernetes_context",
            "variables",
            "pre_deploy_hooks",
            "post_deploy_hooks",
            "health_checks",
        }
        assert set(d.keys()) == expected_keys


# ---------------------------------------------------------------------------
# Deployment dataclass tests
# ---------------------------------------------------------------------------


@pytest.mark.unit
class TestDeploymentDataclass:
    """Tests for the Deployment dataclass."""

    def test_minimal_construction(self):
        env = _make_env()
        dep = Deployment(
            name="app", version="1.0.0", environment=env, artifacts=["app.tar.gz"]
        )
        assert dep.name == "app"
        assert dep.version == "1.0.0"
        assert dep.strategy == "rolling"
        assert dep.timeout == 1800
        assert dep.rollback_on_failure is True
        assert dep.status == DeploymentStatus.PENDING
        assert isinstance(dep.created_at, datetime)
        assert dep.started_at is None
        assert dep.finished_at is None
        assert dep.duration == 0.0
        assert dep.logs == []
        assert dep.metrics == {}

    def test_post_init_sets_created_at(self):
        env = _make_env()
        before = datetime.now(UTC)
        dep = Deployment(name="a", version="1", environment=env, artifacts=[])
        after = datetime.now(UTC)
        assert before <= dep.created_at <= after  # type: ignore

    def test_explicit_created_at_preserved(self):
        env = _make_env()
        ts = datetime(2025, 1, 1, tzinfo=UTC)
        dep = Deployment(
            name="a", version="1", environment=env, artifacts=[], created_at=ts
        )
        assert dep.created_at == ts

    def test_to_dict_contains_all_fields(self):
        env = _make_env()
        dep = Deployment(name="app", version="2.0", environment=env, artifacts=["x"])
        d = dep.to_dict()
        expected_keys = {
            "name",
            "version",
            "environment",
            "artifacts",
            "strategy",
            "timeout",
            "rollback_on_failure",
            "status",
            "created_at",
            "started_at",
            "finished_at",
            "duration",
            "logs",
            "metrics",
            "previous_version",
        }
        assert set(d.keys()) == expected_keys

    def test_to_dict_status_is_string(self):
        env = _make_env()
        dep = Deployment(name="a", version="1", environment=env, artifacts=[])
        d = dep.to_dict()
        assert d["status"] == "pending"

    def test_to_dict_environment_nested(self):
        env = _make_env(name="staging", env_type=EnvironmentType.STAGING)
        dep = Deployment(name="a", version="1", environment=env, artifacts=[])
        d = dep.to_dict()
        assert d["environment"]["name"] == "staging"
        assert d["environment"]["type"] == "staging"

    def test_to_dict_timestamps_iso(self):
        env = _make_env()
        ts = datetime(2025, 6, 15, 12, 0, 0, tzinfo=UTC)
        dep = Deployment(
            name="a",
            version="1",
            environment=env,
            artifacts=[],
            created_at=ts,
            started_at=ts,
        )
        d = dep.to_dict()
        assert "2025-06-15" in d["created_at"]
        assert "2025-06-15" in d["started_at"]
        assert d["finished_at"] is None


# ---------------------------------------------------------------------------
# DeploymentOrchestrator constructor / config loading tests
# ---------------------------------------------------------------------------


@pytest.mark.unit
class TestOrchestratorInit:
    """Test DeploymentOrchestrator initialization and config loading."""

    def test_default_config_path(self, tmp_path):
        """When no config exists, orchestrator initializes with empty state."""
        config = str(tmp_path / "nonexistent.json")
        orch = DeploymentOrchestrator(config_path=config)
        assert orch.config_path == config
        assert orch.environments == {}
        assert orch.deployments == {}

    def test_load_json_config(self, tmp_path):
        config_path = str(tmp_path / "deploy.json")
        envs = [_env_dict("dev", "development", "dev.local")]
        _write_json_config(config_path, envs)
        orch = DeploymentOrchestrator(config_path=config_path)
        assert "dev" in orch.environments
        assert orch.environments["dev"].host == "dev.local"
        assert orch.environments["dev"].type == EnvironmentType.DEVELOPMENT

    def test_load_yaml_config(self, tmp_path):
        config_path = str(tmp_path / "deploy.yaml")
        envs = [_env_dict("staging", "staging", "stage.local")]
        _write_yaml_config(config_path, envs)
        orch = DeploymentOrchestrator(config_path=config_path)
        assert "staging" in orch.environments
        assert orch.environments["staging"].type == EnvironmentType.STAGING

    def test_load_yml_extension(self, tmp_path):
        config_path = str(tmp_path / "deploy.yml")
        envs = [_env_dict("prod", "production", "prod.local")]
        _write_yaml_config(config_path, envs)
        orch = DeploymentOrchestrator(config_path=config_path)
        assert "prod" in orch.environments

    def test_load_config_with_all_env_fields(self, tmp_path):
        config_path = str(tmp_path / "full.json")
        envs = [
            _env_dict(
                "prod",
                "production",
                "prod.example.com",
                port=2222,
                user="admin",
                key_path="/keys/id_rsa",
                docker_registry="registry.io",
                kubernetes_context="prod-ctx",
                variables={"APP_ENV": "production"},
                pre_deploy_hooks=["echo pre"],
                post_deploy_hooks=["echo post"],
                health_checks=[{"type": "http", "endpoint": "http://localhost/health"}],
            )
        ]
        _write_json_config(config_path, envs)
        orch = DeploymentOrchestrator(config_path=config_path)
        env = orch.environments["prod"]
        assert env.port == 2222
        assert env.user == "admin"
        assert env.key_path == "/keys/id_rsa"
        assert env.docker_registry == "registry.io"
        assert env.kubernetes_context == "prod-ctx"
        assert env.variables == {"APP_ENV": "production"}
        assert env.pre_deploy_hooks == ["echo pre"]
        assert env.post_deploy_hooks == ["echo post"]
        assert len(env.health_checks) == 1

    def test_load_multiple_environments(self, tmp_path):
        config_path = str(tmp_path / "multi.json")
        envs = [
            _env_dict("dev", "development", "dev.local"),
            _env_dict("staging", "staging", "stage.local"),
            _env_dict("prod", "production", "prod.local"),
        ]
        _write_json_config(config_path, envs)
        orch = DeploymentOrchestrator(config_path=config_path)
        assert len(orch.environments) == 3

    def test_corrupt_config_does_not_crash(self, tmp_path):
        config_path = str(tmp_path / "bad.json")
        with open(config_path, "w") as f:
            f.write("NOT VALID JSON {{{")
        # Should not raise -- logs a warning instead
        orch = DeploymentOrchestrator(config_path=config_path)
        assert orch.environments == {}

    def test_empty_environments_list(self, tmp_path):
        config_path = str(tmp_path / "empty.json")
        _write_json_config(config_path, [])
        orch = DeploymentOrchestrator(config_path=config_path)
        assert orch.environments == {}


# ---------------------------------------------------------------------------
# create_deployment tests
# ---------------------------------------------------------------------------


@pytest.mark.unit
class TestCreateDeployment:
    """Test DeploymentOrchestrator.create_deployment."""

    def test_create_basic_deployment(self, tmp_path):
        orch = _orchestrator_with_env(tmp_path)
        dep = orch.create_deployment("app", "1.0.0", "staging", ["app.tar.gz"])
        assert dep.name == "app"
        assert dep.version == "1.0.0"
        assert dep.environment.name == "staging"
        assert dep.artifacts == ["app.tar.gz"]
        assert dep.status == DeploymentStatus.PENDING

    def test_create_deployment_stored(self, tmp_path):
        orch = _orchestrator_with_env(tmp_path)
        orch.create_deployment("app", "1.0.0", "staging", ["app.tar.gz"])
        assert "app" in orch.deployments

    def test_create_deployment_with_strategy(self, tmp_path):
        orch = _orchestrator_with_env(tmp_path)
        dep = orch.create_deployment("app", "1.0", "staging", [], strategy="blue_green")
        assert dep.strategy == "blue_green"

    def test_create_deployment_with_timeout(self, tmp_path):
        orch = _orchestrator_with_env(tmp_path)
        dep = orch.create_deployment("app", "1.0", "staging", [], timeout=60)
        assert dep.timeout == 60

    def test_create_deployment_rollback_flag(self, tmp_path):
        orch = _orchestrator_with_env(tmp_path)
        dep = orch.create_deployment(
            "app", "1.0", "staging", [], rollback_on_failure=False
        )
        assert dep.rollback_on_failure is False

    def test_create_deployment_unknown_env_raises(self, tmp_path):
        orch = _orchestrator_with_env(tmp_path)
        with pytest.raises(ValueError, match="Environment 'missing' not found"):
            orch.create_deployment("app", "1.0", "missing", [])

    def test_create_multiple_deployments(self, tmp_path):
        orch = _orchestrator_with_env(tmp_path)
        orch.create_deployment("app1", "1.0", "staging", ["a.tar.gz"])
        orch.create_deployment("app2", "2.0", "staging", ["b.tar.gz"])
        assert len(orch.deployments) == 2
        assert "app1" in orch.deployments
        assert "app2" in orch.deployments

    def test_create_deployment_overwrites_same_name(self, tmp_path):
        orch = _orchestrator_with_env(tmp_path)
        orch.create_deployment("app", "1.0", "staging", ["a.tar.gz"])
        orch.create_deployment("app", "2.0", "staging", ["b.tar.gz"])
        assert orch.deployments["app"].version == "2.0"


# ---------------------------------------------------------------------------
# get_deployment_status / list / cancel
# ---------------------------------------------------------------------------


@pytest.mark.unit
class TestDeploymentQueries:
    """Test status queries, listing, and cancellation."""

    def test_get_status_found(self, tmp_path):
        orch = _orchestrator_with_env(tmp_path)
        orch.create_deployment("app", "1.0", "staging", [])
        result = orch.get_deployment_status("app")
        assert result is not None
        assert result.name == "app"

    def test_get_status_not_found(self, tmp_path):
        orch = _orchestrator_with_env(tmp_path)
        assert orch.get_deployment_status("nope") is None

    def test_list_deployments_empty(self, tmp_path):
        orch = _orchestrator_with_env(tmp_path)
        assert orch.list_deployments() == []

    def test_list_deployments_populated(self, tmp_path):
        orch = _orchestrator_with_env(tmp_path)
        orch.create_deployment("a", "1", "staging", [])
        orch.create_deployment("b", "2", "staging", [])
        result = orch.list_deployments()
        assert len(result) == 2
        names = {d.name for d in result}
        assert names == {"a", "b"}

    def test_cancel_running_deployment(self, tmp_path):
        orch = _orchestrator_with_env(tmp_path)
        dep = orch.create_deployment("app", "1.0", "staging", [])
        dep.status = DeploymentStatus.RUNNING
        assert orch.cancel_deployment("app") is True
        assert dep.status == DeploymentStatus.CANCELLED

    def test_cancel_pending_deployment_fails(self, tmp_path):
        orch = _orchestrator_with_env(tmp_path)
        orch.create_deployment("app", "1.0", "staging", [])
        assert orch.cancel_deployment("app") is False

    def test_cancel_nonexistent_deployment(self, tmp_path):
        orch = _orchestrator_with_env(tmp_path)
        assert orch.cancel_deployment("ghost") is False

    def test_cancel_already_finished(self, tmp_path):
        orch = _orchestrator_with_env(tmp_path)
        dep = orch.create_deployment("app", "1.0", "staging", [])
        dep.status = DeploymentStatus.SUCCESS
        assert orch.cancel_deployment("app") is False


# ---------------------------------------------------------------------------
# deploy lifecycle tests
# ---------------------------------------------------------------------------


@pytest.mark.unit
class TestDeployLifecycle:
    """Test the deploy() method and its lifecycle transitions."""

    def test_deploy_unknown_name_raises(self, tmp_path):
        orch = _orchestrator_with_env(tmp_path)
        with pytest.raises(ValueError, match="Deployment 'missing' not found"):
            orch.deploy("missing")

    def test_deploy_sets_started_at(self, tmp_path):
        orch = _orchestrator_with_env(tmp_path)
        orch.create_deployment("app", "1.0", "staging", [])
        before = datetime.now(UTC)
        result = orch.deploy("app")
        assert result.started_at is not None
        assert result.started_at >= before

    def test_deploy_sets_finished_at(self, tmp_path):
        orch = _orchestrator_with_env(tmp_path)
        orch.create_deployment("app", "1.0", "staging", [])
        result = orch.deploy("app")
        assert result.finished_at is not None

    def test_deploy_computes_duration(self, tmp_path):
        orch = _orchestrator_with_env(tmp_path)
        orch.create_deployment("app", "1.0", "staging", [])
        result = orch.deploy("app")
        assert result.duration >= 0.0

    def test_deploy_no_health_checks_succeeds(self, tmp_path):
        """With no health checks, deployment should succeed."""
        orch = _orchestrator_with_env(tmp_path, env_name="dev", env_type="development")
        orch.create_deployment("app", "1.0", "dev", [])
        result = orch.deploy("app")
        assert result.status == DeploymentStatus.SUCCESS

    def test_deploy_resets_logs(self, tmp_path):
        orch = _orchestrator_with_env(tmp_path)
        dep = orch.create_deployment("app", "1.0", "staging", [])
        dep.logs = ["old log entry"]
        orch.deploy("app")
        # Logs should have been reset at start (old entry gone)
        assert "old log entry" not in dep.logs


# ---------------------------------------------------------------------------
# Health check tests (unit-level, no real network)
# ---------------------------------------------------------------------------


@pytest.mark.unit
class TestHealthChecks:
    """Test _perform_health_checks and underlying check methods."""

    def test_no_health_checks_returns_true(self, tmp_path):
        orch = _orchestrator_with_env(tmp_path)
        dep = orch.create_deployment("app", "1.0", "staging", [])
        assert orch._perform_health_checks(dep) is True

    def test_http_health_check_unreachable(self, tmp_path):
        """HTTP check against a guaranteed-bad endpoint returns False."""
        config_path = str(tmp_path / "deploy.json")
        envs = [
            _env_dict(
                "staging",
                "staging",
                "stage.local",
                health_checks=[
                    {
                        "type": "http",
                        "endpoint": "http://127.0.0.1:1/nope",
                        "timeout": 1,
                    }
                ],
            )
        ]
        _write_json_config(config_path, envs)
        orch = DeploymentOrchestrator(config_path=config_path)
        dep = orch.create_deployment("app", "1.0", "staging", [])
        result = orch._perform_health_checks(dep)
        assert result is False
        assert any("Health check failed" in log for log in dep.logs)

    def test_tcp_health_check_unreachable(self, tmp_path):
        """TCP check against a guaranteed-bad endpoint returns False."""
        config_path = str(tmp_path / "deploy.json")
        envs = [
            _env_dict(
                "staging",
                "staging",
                "stage.local",
                health_checks=[
                    {"type": "tcp", "endpoint": "127.0.0.1:1", "timeout": 1}
                ],
            )
        ]
        _write_json_config(config_path, envs)
        orch = DeploymentOrchestrator(config_path=config_path)
        dep = orch.create_deployment("app", "1.0", "staging", [])
        result = orch._perform_health_checks(dep)
        assert result is False

    def test_unknown_health_check_type(self, tmp_path):
        config_path = str(tmp_path / "deploy.json")
        envs = [
            _env_dict(
                "staging",
                "staging",
                "stage.local",
                health_checks=[{"type": "grpc", "endpoint": "localhost:50051"}],
            )
        ]
        _write_json_config(config_path, envs)
        orch = DeploymentOrchestrator(config_path=config_path)
        dep = orch.create_deployment("app", "1.0", "staging", [])
        result = orch._perform_health_checks(dep)
        assert result is False

    def test_check_http_health_bad_url(self, tmp_path):
        orch = _orchestrator_with_env(tmp_path)
        result = orch._check_http_health("http://127.0.0.1:1/nonexistent", timeout=1)
        assert result is False

    def test_check_tcp_health_bad_port(self, tmp_path):
        orch = _orchestrator_with_env(tmp_path)
        result = orch._check_tcp_health("127.0.0.1:1", timeout=1)
        assert result is False

    def test_check_tcp_health_invalid_format(self, tmp_path):
        orch = _orchestrator_with_env(tmp_path)
        # Missing colon separator should cause ValueError -> False
        result = orch._check_tcp_health("nocolon", timeout=1)
        assert result is False


# ---------------------------------------------------------------------------
# Rollback logic tests
# ---------------------------------------------------------------------------


@pytest.mark.unit
class TestRollback:
    """Test rollback paths in deploy() and _rollback_deployment()."""

    def test_deploy_failed_health_check_without_previous_version_stays_failure(
        self, tmp_path
    ):
        """Without previous_version, rollback cannot succeed and status stays FAILURE."""
        config_path = str(tmp_path / "deploy.json")
        envs = [
            _env_dict(
                "staging",
                "staging",
                "stage.local",
                health_checks=[
                    {
                        "type": "http",
                        "endpoint": "http://127.0.0.1:1/down",
                        "timeout": 1,
                    }
                ],
            )
        ]
        _write_json_config(config_path, envs)
        orch = DeploymentOrchestrator(config_path=config_path)
        orch.create_deployment("app", "1.0", "staging", [], rollback_on_failure=True)
        result = orch.deploy("app")
        assert result.status == DeploymentStatus.FAILURE
        assert any("previous_version is not set" in log for log in result.logs)

    def test_deploy_with_failed_health_check_no_rollback(self, tmp_path):
        """When health checks fail and rollback_on_failure=False, status is FAILURE."""
        config_path = str(tmp_path / "deploy.json")
        envs = [
            _env_dict(
                "staging",
                "staging",
                "stage.local",
                health_checks=[
                    {
                        "type": "http",
                        "endpoint": "http://127.0.0.1:1/down",
                        "timeout": 1,
                    }
                ],
            )
        ]
        _write_json_config(config_path, envs)
        orch = DeploymentOrchestrator(config_path=config_path)
        orch.create_deployment("app", "1.0", "staging", [], rollback_on_failure=False)
        result = orch.deploy("app")
        assert result.status == DeploymentStatus.FAILURE
        assert not any("Rollback failed:" in log for log in result.logs)

    def test_extract_image_tag_and_snapshot_version_matching(self):
        """Verify image tag parsing (ports/digests) and template-bound version checks."""
        assert _extract_image_tag("registry.local/payments:1.0") == "1.0"
        assert _extract_image_tag("registry.local:5000/payments:1.0") == "1.0"
        assert _extract_image_tag("registry.local:5000/payments") is None
        assert (
            _extract_image_tag("registry.local:5000/payments@sha256:deadbeef") is None
        )
        assert (
            _extract_image_tag("registry.local:5000/payments:1.0@sha256:deadbeef")
            == "1.0"
        )
        assert _extract_image_tag("nginx:1.25") == "1.25"
        assert _extract_image_tag("nginx") is None

        port_only_snapshot = _KubernetesDeploymentSnapshot(
            revision=1,
            template_json=json.dumps(
                {
                    "spec": {
                        "containers": [
                            {"name": "app", "image": "registry.local:5000/payments"}
                        ]
                    }
                }
            ),
        )
        assert _snapshot_matches_version(port_only_snapshot, "5000") is False

        agreeing_labels_snapshot = _KubernetesDeploymentSnapshot(
            revision=1,
            template_json=json.dumps(
                {
                    "metadata": {
                        "labels": {
                            "app.kubernetes.io/version": "1.0",
                            "version": "1.0",
                        }
                    },
                    "spec": {
                        "containers": [
                            {
                                "name": "app",
                                "image": "registry.local:5000/payments@sha256:abcdef",
                            }
                        ]
                    },
                }
            ),
        )
        assert _snapshot_matches_version(agreeing_labels_snapshot, "1.0") is True

        disagreeing_labels_snapshot = _KubernetesDeploymentSnapshot(
            revision=1,
            template_json=json.dumps(
                {
                    "metadata": {
                        "labels": {
                            "app.kubernetes.io/version": "1.0",
                            "version": "1.1",
                        }
                    },
                    "spec": {
                        "containers": [
                            {"name": "app", "image": "registry.local/payments:1.0"}
                        ]
                    },
                }
            ),
        )
        assert _snapshot_matches_version(disagreeing_labels_snapshot, "1.0") is False

    def test_deploy_production_k8s_rolling_rollback_restores_and_confirms(
        self, tmp_path, monkeypatch
    ):
        """Supported Kubernetes rolling rollback pins revisions and verifies live state."""
        orch, state_dir = _setup_prod_k8s_env(
            tmp_path,
            monkeypatch,
            {"prod-ctx/payments/payments-api": ["registry.local/payments:1.0"]},
        )
        manifest = _write_k8s_deployment_manifest(
            tmp_path / "payments.yaml",
            name="payments-api",
            namespace="payments",
        )
        orch.create_deployment(
            "payments-release",
            "2.0",
            "prod",
            [manifest],
            strategy="rolling",
            timeout=30,
            rollback_on_failure=True,
            previous_version="1.0",
        )

        result = orch.deploy("payments-release")

        assert result.status == DeploymentStatus.ROLLED_BACK
        deployments = json.loads(
            (state_dir / "deployments.json").read_text(encoding="utf-8")
        )
        final_dep = deployments["prod-ctx/payments/payments-api"]
        assert final_dep["revision"] == 3
        assert final_dep["generation"] == 3
        assert (
            final_dep["template"]["spec"]["containers"][0]["image"]
            == "registry.local/payments:1.0"
        )

        calls = _read_kubectl_calls(state_dir)
        assert len(calls) == 8
        assert calls[0] == [
            "--context",
            "prod-ctx",
            "-n",
            "payments",
            "get",
            "deployment/payments-api",
            "-o",
            "json",
        ]
        assert calls[1][:4] == ["--context", "prod-ctx", "apply", "-f"]
        assert calls[2] == calls[0]
        assert calls[3] == calls[0]
        assert calls[4] == [
            "--context",
            "prod-ctx",
            "-n",
            "payments",
            "rollout",
            "undo",
            "deployment/payments-api",
            "--to-revision=1",
        ]
        assert calls[5] == calls[0]
        assert calls[6] == [
            "--context",
            "prod-ctx",
            "-n",
            "payments",
            "rollout",
            "status",
            "deployment/payments-api",
            "--revision=3",
            "--timeout=30s",
        ]
        assert calls[7] == calls[0]
        assert any(
            "Rolled back Kubernetes deployment 'payments-api' to version 1.0 "
            "(target revision 1, confirmed revision 3)" in log
            for log in result.logs
        )

    def test_deploy_production_k8s_multi_revision_history_rollback(
        self, tmp_path, monkeypatch
    ):
        """Rollback in a multi-revision history pins the exact pre-apply revision."""
        orch, state_dir = _setup_prod_k8s_env(
            tmp_path,
            monkeypatch,
            {
                "prod-ctx/payments/payments-api": [
                    "registry.local/payments:0.8",
                    "registry.local/payments:0.9",
                    "registry.local/payments:1.0",
                ]
            },
        )
        manifest = _write_k8s_deployment_manifest(tmp_path / "payments.yaml")
        orch.create_deployment(
            "payments-release",
            "2.0",
            "prod",
            [manifest],
            strategy="rolling",
            timeout=30,
            rollback_on_failure=True,
            previous_version="1.0",
        )

        result = orch.deploy("payments-release")

        assert result.status == DeploymentStatus.ROLLED_BACK
        deployments = json.loads(
            (state_dir / "deployments.json").read_text(encoding="utf-8")
        )
        final_dep = deployments["prod-ctx/payments/payments-api"]
        assert final_dep["revision"] == 5
        assert (
            final_dep["template"]["spec"]["containers"][0]["image"]
            == "registry.local/payments:1.0"
        )
        calls = _read_kubectl_calls(state_dir)
        undo_calls = [c for c in calls if "undo" in c]
        status_calls = [c for c in calls if "status" in c]
        assert undo_calls == [
            [
                "--context",
                "prod-ctx",
                "-n",
                "payments",
                "rollout",
                "undo",
                "deployment/payments-api",
                "--to-revision=3",
            ]
        ]
        assert status_calls == [
            [
                "--context",
                "prod-ctx",
                "-n",
                "payments",
                "rollout",
                "status",
                "deployment/payments-api",
                "--revision=5",
                "--timeout=30s",
            ]
        ]
        assert any(
            "Rolled back Kubernetes deployment 'payments-api' to version 1.0 "
            "(target revision 3, confirmed revision 5)" in log
            for log in result.logs
        )

    def test_deploy_production_k8s_multi_artifact_same_target_preserves_original_pre_apply(
        self, tmp_path, monkeypatch
    ):
        """Multiple manifests touching the same Deployment keep original pre-apply state."""
        orch, state_dir = _setup_prod_k8s_env(
            tmp_path,
            monkeypatch,
            {"prod-ctx/payments/payments-api": ["registry.local/payments:1.0"]},
        )
        manifest_first = _write_k8s_deployment_manifest(
            tmp_path / "payments-step1.yaml",
            image="registry.local/payments:2.0-rc1",
        )
        manifest_second = _write_k8s_deployment_manifest(
            tmp_path / "payments-step2.yaml",
            image="registry.local/payments:2.0",
        )
        orch.create_deployment(
            "payments-release",
            "2.0",
            "prod",
            [manifest_first, manifest_second],
            strategy="rolling",
            timeout=30,
            rollback_on_failure=True,
            previous_version="1.0",
        )

        result = orch.deploy("payments-release")

        assert result.status == DeploymentStatus.ROLLED_BACK
        calls = _read_kubectl_calls(state_dir)
        undo_calls = [c for c in calls if "undo" in c]
        status_calls = [c for c in calls if "status" in c]
        assert undo_calls == [
            [
                "--context",
                "prod-ctx",
                "-n",
                "payments",
                "rollout",
                "undo",
                "deployment/payments-api",
                "--to-revision=1",
            ]
        ]
        assert status_calls == [
            [
                "--context",
                "prod-ctx",
                "-n",
                "payments",
                "rollout",
                "status",
                "deployment/payments-api",
                "--revision=4",
                "--timeout=30s",
            ]
        ]
        deployments = json.loads(
            (state_dir / "deployments.json").read_text(encoding="utf-8")
        )
        assert (
            deployments["prod-ctx/payments/payments-api"]["template"]["spec"][
                "containers"
            ][0]["image"]
            == "registry.local/payments:1.0"
        )

    def test_deploy_production_k8s_async_revision_bump_reconciles_and_confirms(
        self, tmp_path, monkeypatch
    ):
        """Async deployment-controller revision bump pins status to post_apply + 1."""
        orch, state_dir = _setup_prod_k8s_env(
            tmp_path,
            monkeypatch,
            {"prod-ctx/payments/payments-api": ["registry.local/payments:1.0"]},
            fail_config={"async_revision_bump": True},
        )
        manifest = _write_k8s_deployment_manifest(tmp_path / "payments.yaml")
        orch.create_deployment(
            "payments-release",
            "2.0",
            "prod",
            [manifest],
            strategy="rolling",
            timeout=30,
            rollback_on_failure=True,
            previous_version="1.0",
        )

        result = orch.deploy("payments-release")

        assert result.status == DeploymentStatus.ROLLED_BACK
        calls = _read_kubectl_calls(state_dir)
        status_calls = [c for c in calls if "status" in c]
        assert status_calls == [
            [
                "--context",
                "prod-ctx",
                "-n",
                "payments",
                "rollout",
                "status",
                "deployment/payments-api",
                "--revision=3",
                "--timeout=30s",
            ]
        ]
        deployments = json.loads(
            (state_dir / "deployments.json").read_text(encoding="utf-8")
        )
        final_dep = deployments["prod-ctx/payments/payments-api"]
        assert final_dep["revision"] == 3
        assert final_dep["observed_generation"] == 3
        assert any(
            "(target revision 1, confirmed revision 3)" in log for log in result.logs
        )

    def test_deploy_production_k8s_template_version_label_with_digest_image(
        self, tmp_path, monkeypatch
    ):
        """Template version labels verify digest-pinned images and ignore pod-template-hash."""
        pre_template = {
            "metadata": {
                "labels": {
                    "app.kubernetes.io/version": "1.0",
                    "pod-template-hash": "7c9d5b6f8",
                }
            },
            "spec": {
                "containers": [
                    {
                        "name": "payments-api",
                        "image": "registry.local:5000/payments@sha256:1111111111111111",
                    }
                ]
            },
        }
        orch, state_dir = _setup_prod_k8s_env(
            tmp_path,
            monkeypatch,
            {"prod-ctx/payments/payments-api": [pre_template]},
        )
        manifest = _write_k8s_deployment_manifest(
            tmp_path / "payments.yaml",
            image="registry.local:5000/payments@sha256:2222222222222222",
            template_labels={"app.kubernetes.io/version": "2.0"},
        )
        orch.create_deployment(
            "payments-release",
            "2.0",
            "prod",
            [manifest],
            strategy="rolling",
            timeout=30,
            rollback_on_failure=True,
            previous_version="1.0",
        )

        result = orch.deploy("payments-release")

        assert result.status == DeploymentStatus.ROLLED_BACK
        deployments = json.loads(
            (state_dir / "deployments.json").read_text(encoding="utf-8")
        )
        assert (
            deployments["prod-ctx/payments/payments-api"]["template"]["metadata"][
                "labels"
            ]["app.kubernetes.io/version"]
            == "1.0"
        )

    def test_deploy_production_k8s_template_version_label_contradiction_fails_closed(
        self, tmp_path, monkeypatch
    ):
        """Contradictory spec.template version label rejects rollback before undo."""
        contradictory_template = {
            "metadata": {"labels": {"app.kubernetes.io/version": "1.5"}},
            "spec": {
                "containers": [
                    {
                        "name": "payments-api",
                        "image": "registry.local/payments:1.0",
                    }
                ]
            },
        }
        orch, state_dir = _setup_prod_k8s_env(
            tmp_path,
            monkeypatch,
            {"prod-ctx/payments/payments-api": [contradictory_template]},
        )
        manifest = _write_k8s_deployment_manifest(
            tmp_path / "payments.yaml",
            image="registry.local/payments:2.0",
            template_labels={"app.kubernetes.io/version": "2.0"},
            deployment_labels={"app.kubernetes.io/version": "1.0"},
        )
        orch.create_deployment(
            "payments-release",
            "2.0",
            "prod",
            [manifest],
            strategy="rolling",
            rollback_on_failure=True,
            previous_version="1.0",
        )

        result = orch.deploy("payments-release")

        assert result.status == DeploymentStatus.FAILURE
        assert any(
            "does not match declared previous_version" in log for log in result.logs
        )
        calls = _read_kubectl_calls(state_dir)
        assert len([c for c in calls if "undo" in c]) == 0
        assert len([c for c in calls if "status" in c]) == 0

    def test_deploy_production_k8s_previous_version_mismatch_fails_closed_without_undo(
        self, tmp_path, monkeypatch
    ):
        """Declared previous_version mismatch against pre-apply revision runs 0 undos."""
        orch, state_dir = _setup_prod_k8s_env(
            tmp_path,
            monkeypatch,
            {
                "prod-ctx/payments/payments-api": {
                    "deployment_labels": {"app.kubernetes.io/version": "1.0"},
                    "revision": 1,
                    "template": {
                        "spec": {
                            "containers": [
                                {
                                    "name": "payments-api",
                                    "image": "registry.local/payments:0.9",
                                }
                            ]
                        }
                    },
                }
            },
        )
        manifest = _write_k8s_deployment_manifest(tmp_path / "payments.yaml")
        orch.create_deployment(
            "payments-release",
            "2.0",
            "prod",
            [manifest],
            strategy="rolling",
            rollback_on_failure=True,
            previous_version="1.0",
        )

        result = orch.deploy("payments-release")

        assert result.status == DeploymentStatus.FAILURE
        assert any(
            "pre-apply revision 1 does not match declared previous_version '1.0'" in log
            for log in result.logs
        )
        calls = _read_kubectl_calls(state_dir)
        assert len([c for c in calls if "undo" in c]) == 0
        assert len([c for c in calls if "status" in c]) == 0

    def test_deploy_production_k8s_unchanged_noop_apply_never_undoes_earlier_revision(
        self, tmp_path, monkeypatch
    ):
        """Unchanged forward apply leaves revision unchanged and runs 0 rollout undos."""
        orch, state_dir = _setup_prod_k8s_env(
            tmp_path,
            monkeypatch,
            {
                "prod-ctx/payments/payments-api": [
                    "registry.local/payments:0.9",
                    "registry.local/payments:1.0",
                ]
            },
            variables={"IMAGE_TAG": "1.0"},
        )
        manifest = _write_k8s_deployment_manifest(tmp_path / "payments.yaml")
        orch.create_deployment(
            "payments-release",
            "1.0",
            "prod",
            [manifest],
            strategy="rolling",
            rollback_on_failure=True,
            previous_version="1.0",
        )

        result = orch.deploy("payments-release")

        assert result.status == DeploymentStatus.FAILURE
        assert any(
            "did not advance revision or mutate spec.template" in log
            for log in result.logs
        )
        calls = _read_kubectl_calls(state_dir)
        assert len([c for c in calls if "undo" in c]) == 0
        deployments = json.loads(
            (state_dir / "deployments.json").read_text(encoding="utf-8")
        )
        dep_state = deployments["prod-ctx/payments/payments-api"]
        assert dep_state["revision"] == 2
        assert (
            dep_state["template"]["spec"]["containers"][0]["image"]
            == "registry.local/payments:1.0"
        )

    def test_deploy_production_k8s_brand_new_deployment_healthy_succeeds(
        self, tmp_path, monkeypatch
    ):
        """Brand-new Deployment absent before apply succeeds forward when healthy."""
        orch, state_dir = _setup_prod_k8s_env(
            tmp_path,
            monkeypatch,
            {},
            health_checks=[],
        )
        manifest = _write_k8s_deployment_manifest(tmp_path / "payments.yaml")
        orch.create_deployment(
            "payments-release",
            "2.0",
            "prod",
            [manifest],
            strategy="rolling",
            rollback_on_failure=True,
            previous_version="1.0",
        )

        result = orch.deploy("payments-release")

        assert result.status == DeploymentStatus.SUCCESS
        deployments = json.loads(
            (state_dir / "deployments.json").read_text(encoding="utf-8")
        )
        assert deployments["prod-ctx/payments/payments-api"]["revision"] == 1

    def test_deploy_production_k8s_brand_new_deployment_unhealthy_fails_closed(
        self, tmp_path, monkeypatch
    ):
        """Brand-new Deployment failing health checks cannot roll back and runs 0 undos."""
        orch, state_dir = _setup_prod_k8s_env(
            tmp_path,
            monkeypatch,
            {},
        )
        manifest = _write_k8s_deployment_manifest(tmp_path / "payments.yaml")
        orch.create_deployment(
            "payments-release",
            "2.0",
            "prod",
            [manifest],
            strategy="rolling",
            rollback_on_failure=True,
            previous_version="1.0",
        )

        result = orch.deploy("payments-release")

        assert result.status == DeploymentStatus.FAILURE
        assert any("no verified pre-apply revision" in log for log in result.logs)
        calls = _read_kubectl_calls(state_dir)
        assert len([c for c in calls if "undo" in c]) == 0
        assert len([c for c in calls if "status" in c]) == 0

    def test_deploy_production_k8s_rogue_undo_wrong_revision_fails_closed(
        self, tmp_path, monkeypatch
    ):
        """Rogue rollout undo restoring the wrong revision fails closed before status."""
        orch, state_dir = _setup_prod_k8s_env(
            tmp_path,
            monkeypatch,
            {
                "prod-ctx/payments/payments-api": [
                    "registry.local/payments:0.8",
                    "registry.local/payments:1.0",
                ]
            },
            fail_config={"undo_wrong_revision": 1},
        )
        manifest = _write_k8s_deployment_manifest(tmp_path / "payments.yaml")
        orch.create_deployment(
            "payments-release",
            "2.0",
            "prod",
            [manifest],
            strategy="rolling",
            rollback_on_failure=True,
            previous_version="1.0",
        )

        result = orch.deploy("payments-release")

        assert result.status == DeploymentStatus.FAILURE
        assert any(
            "did not restore expected spec.template" in log for log in result.logs
        )
        calls = _read_kubectl_calls(state_dir)
        assert len([c for c in calls if "undo" in c]) == 1
        assert len([c for c in calls if "status" in c]) == 0

    def test_deploy_production_k8s_noop_undo_fails_closed(self, tmp_path, monkeypatch):
        """No-op rollout undo exiting 0 fails closed before rollout status."""
        orch, state_dir = _setup_prod_k8s_env(
            tmp_path,
            monkeypatch,
            {"prod-ctx/payments/payments-api": ["registry.local/payments:1.0"]},
            fail_config={"undo_noop": True},
        )
        manifest = _write_k8s_deployment_manifest(tmp_path / "payments.yaml")
        orch.create_deployment(
            "payments-release",
            "2.0",
            "prod",
            [manifest],
            strategy="rolling",
            rollback_on_failure=True,
            previous_version="1.0",
        )

        result = orch.deploy("payments-release")

        assert result.status == DeploymentStatus.FAILURE
        assert any(
            "did not restore expected spec.template" in log for log in result.logs
        )
        calls = _read_kubectl_calls(state_dir)
        assert len([c for c in calls if "undo" in c]) == 1
        assert len([c for c in calls if "status" in c]) == 0

    def test_deploy_production_k8s_concurrent_drift_after_apply_fails_closed(
        self, tmp_path, monkeypatch
    ):
        """External cluster drift between apply and rollback aborts before undo."""
        orch, state_dir = _setup_prod_k8s_env(
            tmp_path,
            monkeypatch,
            {"prod-ctx/payments/payments-api": ["registry.local/payments:1.0"]},
            fail_config={"drift_after_apply": {"image": "registry.local/payments:9.9"}},
        )
        manifest = _write_k8s_deployment_manifest(tmp_path / "payments.yaml")
        orch.create_deployment(
            "payments-release",
            "2.0",
            "prod",
            [manifest],
            strategy="rolling",
            rollback_on_failure=True,
            previous_version="1.0",
        )

        result = orch.deploy("payments-release")

        assert result.status == DeploymentStatus.FAILURE
        assert any(
            "live cluster state drifted after apply" in log for log in result.logs
        )
        calls = _read_kubectl_calls(state_dir)
        assert len([c for c in calls if "undo" in c]) == 0
        assert len([c for c in calls if "status" in c]) == 0

    def test_deploy_production_k8s_drift_after_status_fails_closed(
        self, tmp_path, monkeypatch
    ):
        """Post-status cluster drift invalidates rollback confirmation."""
        orch, state_dir = _setup_prod_k8s_env(
            tmp_path,
            monkeypatch,
            {"prod-ctx/payments/payments-api": ["registry.local/payments:1.0"]},
            fail_config={
                "drift_after_status": {"image": "registry.local/payments:3.0"}
            },
        )
        manifest = _write_k8s_deployment_manifest(tmp_path / "payments.yaml")
        orch.create_deployment(
            "payments-release",
            "2.0",
            "prod",
            [manifest],
            strategy="rolling",
            rollback_on_failure=True,
            previous_version="1.0",
        )

        result = orch.deploy("payments-release")

        assert result.status == DeploymentStatus.FAILURE
        assert any(
            "finished on unexpected revision" in log
            or "drifted from expected restored template" in log
            for log in result.logs
        )
        calls = _read_kubectl_calls(state_dir)
        assert len([c for c in calls if "undo" in c]) == 1
        assert len([c for c in calls if "status" in c]) == 1

    @pytest.mark.parametrize(
        ("drift_cfg", "expected_error"),
        [
            (
                {
                    "status_replicas": 0,
                    "available_replicas": 0,
                    "ready_replicas": 0,
                },
                "availableReplicas=0 < replicas=2",
            ),
            (
                {
                    "status_replicas": 0,
                    "updated_replicas": 0,
                    "available_replicas": 0,
                    "ready_replicas": 0,
                },
                "updatedReplicas=0 < replicas=2",
            ),
            (
                {"unavailable_replicas": 1},
                "unavailableReplicas=1",
            ),
        ],
    )
    def test_deploy_production_k8s_post_status_omitted_zero_or_unavailable_replicas_fails_closed(
        self, tmp_path, monkeypatch, drift_cfg, expected_error
    ):
        """Go-omitempty omitted zero replica counts and unavailableReplicas > 0 fail closed."""
        orch, state_dir = _setup_prod_k8s_env(
            tmp_path,
            monkeypatch,
            {"prod-ctx/payments/payments-api": ["registry.local/payments:1.0"]},
            fail_config={"drift_after_status": drift_cfg},
        )
        manifest = _write_k8s_deployment_manifest(tmp_path / "payments.yaml")
        orch.create_deployment(
            "payments-release",
            "2.0",
            "prod",
            [manifest],
            strategy="rolling",
            rollback_on_failure=True,
            previous_version="1.0",
        )

        result = orch.deploy("payments-release")

        assert result.status == DeploymentStatus.FAILURE
        assert any(expected_error in log for log in result.logs)
        calls = _read_kubectl_calls(state_dir)
        assert len([c for c in calls if "undo" in c]) == 1
        assert len([c for c in calls if "status" in c]) == 1

    def test_deploy_production_k8s_rollout_status_failure_stays_failure_single_attempt(
        self, tmp_path, monkeypatch
    ):
        """Failed rollout confirmation leaves status FAILURE and never retries rollback."""
        orch, state_dir = _setup_prod_k8s_env(
            tmp_path,
            monkeypatch,
            {"prod-ctx/payments/payments-api": ["registry.local/payments:1.0"]},
            fail_config={"status_error": "timed out waiting for rollout condition"},
        )
        manifest = _write_k8s_deployment_manifest(tmp_path / "payments.yaml")
        orch.create_deployment(
            "payments-release",
            "2.0",
            "prod",
            [manifest],
            strategy="rolling",
            timeout=15,
            rollback_on_failure=True,
            previous_version="1.0",
        )

        result = orch.deploy("payments-release")

        assert result.status == DeploymentStatus.FAILURE
        assert any(
            "timed out waiting for rollout condition" in log for log in result.logs
        )
        calls = _read_kubectl_calls(state_dir)
        undo_calls = [c for c in calls if "undo" in c]
        status_calls = [c for c in calls if "status" in c]
        assert len(undo_calls) == 1
        assert "--to-revision=1" in undo_calls[0]
        assert len(status_calls) == 1
        assert "--revision=3" in status_calls[0]

    def test_deploy_production_k8s_rollout_undo_failure_stays_failure_single_attempt(
        self, tmp_path, monkeypatch
    ):
        """Non-zero rollout undo leaves status FAILURE with a single rollback attempt."""
        orch, state_dir = _setup_prod_k8s_env(
            tmp_path,
            monkeypatch,
            {"prod-ctx/payments/payments-api": ["registry.local/payments:1.0"]},
            fail_config={"undo_error": "forbidden: cannot patch deployments"},
        )
        manifest = _write_k8s_deployment_manifest(tmp_path / "payments.yaml")
        orch.create_deployment(
            "payments-release",
            "2.0",
            "prod",
            [manifest],
            strategy="rolling",
            rollback_on_failure=True,
            previous_version="1.0",
        )

        result = orch.deploy("payments-release")

        assert result.status == DeploymentStatus.FAILURE
        assert any("forbidden: cannot patch deployments" in log for log in result.logs)
        calls = _read_kubectl_calls(state_dir)
        undo_calls = [c for c in calls if "undo" in c]
        assert len(undo_calls) == 1
        assert "--to-revision=1" in undo_calls[0]
        assert len([c for c in calls if "status" in c]) == 0

    def test_deploy_production_apply_failure_does_not_undo_unapplied_deployment(
        self, tmp_path, monkeypatch
    ):
        """When kubectl apply fails, rollback never undoes an unapplied cluster workload."""
        orch, state_dir = _setup_prod_k8s_env(
            tmp_path,
            monkeypatch,
            {"prod-ctx/payments/payments-api": ["registry.local/payments:1.0"]},
            fail_config={"apply_error": "admission webhook rejected manifest"},
            health_checks=[],
        )
        manifest = _write_k8s_deployment_manifest(tmp_path / "payments.yaml")
        orch.create_deployment(
            "payments-release",
            "2.0",
            "prod",
            [manifest],
            strategy="rolling",
            rollback_on_failure=True,
            previous_version="1.0",
        )

        result = orch.deploy("payments-release")

        assert result.status == DeploymentStatus.FAILURE
        assert any(
            "no verified Kubernetes Deployment target was applied" in log
            for log in result.logs
        )
        calls = _read_kubectl_calls(state_dir)
        assert len(calls) == 2
        assert calls[0][:5] == ["--context", "prod-ctx", "-n", "payments", "get"]
        assert calls[1][:4] == ["--context", "prod-ctx", "apply", "-f"]
        assert len([c for c in calls if "undo" in c]) == 0

    def test_deploy_production_zero_matching_manifests_never_runs_kubectl_undo(
        self, tmp_path, monkeypatch
    ):
        """A manifest with zero Deployment resources never triggers kubectl rollout undo."""
        orch, state_dir = _setup_prod_k8s_env(
            tmp_path,
            monkeypatch,
            {"prod-ctx/payments/unrelated-api": ["registry.local/unrelated:1.0"]},
            variables={},
        )
        configmap_manifest = tmp_path / "configmap.yaml"
        configmap_manifest.write_text(
            yaml.safe_dump(
                {
                    "apiVersion": "v1",
                    "kind": "ConfigMap",
                    "metadata": {"name": "app-config", "namespace": "payments"},
                    "data": {"mode": "strict"},
                }
            ),
            encoding="utf-8",
        )
        orch.create_deployment(
            "unrelated-api",
            "2.0",
            "prod",
            [str(configmap_manifest)],
            strategy="rolling",
            rollback_on_failure=True,
            previous_version="1.0",
        )

        result = orch.deploy("unrelated-api")

        assert result.status == DeploymentStatus.FAILURE
        assert any(
            "no verified Kubernetes Deployment target was applied" in log
            for log in result.logs
        )
        calls = _read_kubectl_calls(state_dir)
        assert len(calls) == 1
        assert calls[0][:4] == ["--context", "prod-ctx", "apply", "-f"]

    def test_deploy_staging_never_undoes_unrelated_k8s_deployment(
        self, tmp_path, monkeypatch
    ):
        """Staging/Docker failure stays FAILURE and never runs kubectl undo."""
        bin_dir = _install_local_kubectl(tmp_path)
        state_dir = tmp_path / "k8s_state"
        _seed_k8s_state(
            state_dir,
            {
                "prod-ctx/default/app": [
                    "registry.local/app:1.0",
                    "registry.local/app:2.0",
                ]
            },
        )
        monkeypatch.setenv("PATH", f"{bin_dir}{os.pathsep}{os.environ.get('PATH', '')}")
        monkeypatch.setenv("CODOMYRMEX_TEST_K8S_STATE_DIR", str(state_dir))

        config_path = str(tmp_path / "deploy.json")
        envs = [
            _env_dict(
                "staging",
                "staging",
                "stage.local",
                kubernetes_context="prod-ctx",
                health_checks=[
                    {"type": "tcp", "endpoint": "127.0.0.1:1", "timeout": 1}
                ],
            )
        ]
        _write_json_config(config_path, envs)
        orch = DeploymentOrchestrator(config_path=config_path)
        orch.create_deployment(
            "app",
            "2.0",
            "staging",
            [],
            strategy="rolling",
            rollback_on_failure=True,
            previous_version="1.0",
        )

        result = orch.deploy("app")

        assert result.status == DeploymentStatus.FAILURE
        assert any("Rollback failed:" in log for log in result.logs)
        assert _read_kubectl_calls(state_dir) == []
        deployments = json.loads(
            (state_dir / "deployments.json").read_text(encoding="utf-8")
        )
        assert deployments["prod-ctx/default/app"]["revision"] == 2
        assert (
            deployments["prod-ctx/default/app"]["template"]["spec"]["containers"][0][
                "image"
            ]
            == "registry.local/app:2.0"
        )

    def test_deploy_development_docker_never_undoes_k8s_and_stays_failure(
        self, tmp_path, monkeypatch
    ):
        """Development/Docker rolling rollback stays FAILURE and never calls kubectl."""
        bin_dir = _install_local_kubectl(tmp_path)
        state_dir = tmp_path / "k8s_state"
        _seed_k8s_state(
            state_dir,
            {
                "prod-ctx/default/dev-app": [
                    "registry.local/dev-app:1.0",
                    "registry.local/dev-app:2.0",
                ]
            },
        )
        monkeypatch.setenv("PATH", f"{bin_dir}{os.pathsep}{os.environ.get('PATH', '')}")
        monkeypatch.setenv("CODOMYRMEX_TEST_K8S_STATE_DIR", str(state_dir))

        config_path = str(tmp_path / "deploy.json")
        envs = [
            _env_dict(
                "dev",
                "development",
                "localhost",
                kubernetes_context="prod-ctx",
                health_checks=[
                    {"type": "tcp", "endpoint": "127.0.0.1:1", "timeout": 1}
                ],
            )
        ]
        _write_json_config(config_path, envs)
        orch = DeploymentOrchestrator(config_path=config_path)
        orch.create_deployment(
            "dev-app",
            "2.0",
            "dev",
            [],
            strategy="rolling",
            rollback_on_failure=True,
            previous_version="1.0",
        )

        result = orch.deploy("dev-app")

        assert result.status == DeploymentStatus.FAILURE
        if orch.docker_client is not None:
            assert any(
                "Docker rolling rollback is not supported" in log for log in result.logs
            )
        else:
            assert any(
                "only supported for Kubernetes production deployments" in log
                for log in result.logs
            )
        assert _read_kubectl_calls(state_dir) == []

    def test_deploy_production_missing_provider_stays_failure(self, tmp_path):
        """Production rollback with no Kubernetes/Docker provider stays FAILURE."""
        config_path = str(tmp_path / "deploy.json")
        envs = [
            _env_dict(
                "prod",
                "production",
                "prod.local",
                health_checks=[
                    {"type": "tcp", "endpoint": "127.0.0.1:1", "timeout": 1}
                ],
            )
        ]
        _write_json_config(config_path, envs)
        orch = DeploymentOrchestrator(config_path=config_path)
        orch.k8s_client = None
        orch.docker_client = None
        orch.create_deployment(
            "app",
            "2.0",
            "prod",
            [],
            strategy="rolling",
            rollback_on_failure=True,
            previous_version="1.0",
        )

        result = orch.deploy("app")

        assert result.status == DeploymentStatus.FAILURE
        assert any(
            "no supported rollback provider is configured" in log for log in result.logs
        )

    def test_deploy_production_docker_only_provider_stays_failure(self, tmp_path):
        """Production rollback with only Docker configured stays FAILURE with diagnostic."""
        config_path = str(tmp_path / "deploy.json")
        envs = [
            _env_dict(
                "prod",
                "production",
                "prod.local",
                health_checks=[
                    {"type": "tcp", "endpoint": "127.0.0.1:1", "timeout": 1}
                ],
            )
        ]
        _write_json_config(config_path, envs)
        orch = DeploymentOrchestrator(config_path=config_path)
        if orch.docker_client is None:
            pytest.skip("docker SDK client not initialized in this environment")
        orch.k8s_client = None
        orch.create_deployment(
            "app",
            "2.0",
            "prod",
            [],
            strategy="rolling",
            rollback_on_failure=True,
            previous_version="1.0",
        )

        result = orch.deploy("app")

        assert result.status == DeploymentStatus.FAILURE
        assert any(
            "Docker rolling rollback is not supported" in log for log in result.logs
        )

    @pytest.mark.parametrize("strategy", ["blue_green", "canary", "custom"])
    def test_deploy_production_unsupported_strategies_never_undo_and_stay_failure(
        self, tmp_path, monkeypatch, strategy
    ):
        """blue_green, canary, and default/custom strategies stay FAILURE with no undo."""
        orch, state_dir = _setup_prod_k8s_env(
            tmp_path,
            monkeypatch,
            {"prod-ctx/payments/payments-api": ["registry.local/payments:1.0"]},
        )
        manifest = _write_k8s_deployment_manifest(tmp_path / "payments.yaml")
        orch.create_deployment(
            "payments-release",
            "2.0",
            "prod",
            [manifest],
            strategy=strategy,
            rollback_on_failure=True,
            previous_version="1.0",
        )

        result = orch.deploy("payments-release")

        assert result.status == DeploymentStatus.FAILURE
        assert any(
            "not supported" in log or "unsupported" in log for log in result.logs
        )
        calls = _read_kubectl_calls(state_dir)
        assert len(calls) == 3
        assert calls[0][:5] == ["--context", "prod-ctx", "-n", "payments", "get"]
        assert calls[1][:4] == ["--context", "prod-ctx", "apply", "-f"]
        assert calls[2][:5] == ["--context", "prod-ctx", "-n", "payments", "get"]
        assert len([c for c in calls if "undo" in c]) == 0

    def test_rollback_direct_production_k8s_without_prior_deploy_fails_closed(
        self, tmp_path, monkeypatch
    ):
        """Direct _rollback_deployment without bound deploy() snapshots fails closed."""
        orch, state_dir = _setup_prod_k8s_env(
            tmp_path,
            monkeypatch,
            {
                "prod-ctx/payments/payments-api": [
                    "registry.local/payments:1.0",
                    "registry.local/payments:2.0",
                ]
            },
        )
        manifest = _write_k8s_deployment_manifest(tmp_path / "payments.yaml")
        dep = orch.create_deployment(
            "payments-release",
            "2.0",
            "prod",
            [manifest],
            strategy="rolling",
            previous_version="1.0",
        )

        with pytest.raises(
            RollbackError,
            match="no verified Kubernetes Deployment target was applied",
        ):
            orch._rollback_deployment(dep)

        assert _read_kubectl_calls(state_dir) == []

    def test_rollback_direct_rejects_missing_version_and_unsupported_backends(
        self, tmp_path
    ):
        """Direct _rollback_deployment calls raise RollbackError instead of no-oping."""
        orch = _orchestrator_with_env(tmp_path)

        missing_prev = orch.create_deployment("app-no-prev", "2.0", "staging", [])
        with pytest.raises(RollbackError, match="previous_version is not set"):
            orch._rollback_deployment(missing_prev)

        blank_prev = orch.create_deployment(
            "app-blank-prev",
            "2.0",
            "staging",
            [],
            previous_version="   ",
        )
        with pytest.raises(RollbackError, match="previous_version is not set"):
            orch._rollback_deployment(blank_prev)

        staging_rolling = orch.create_deployment(
            "app-staging",
            "2.0",
            "staging",
            [],
            strategy="rolling",
            previous_version="1.0",
        )
        with pytest.raises(RollbackError, match="not supported|only supported"):
            orch._rollback_deployment(staging_rolling)

        blue_green = orch.create_deployment(
            "app-bg",
            "2.0",
            "staging",
            [],
            strategy="blue_green",
            previous_version="1.0",
        )
        with pytest.raises(RollbackError, match="blue_green rollback is not supported"):
            orch._rollback_deployment(blue_green)

        canary = orch.create_deployment(
            "app-canary",
            "2.0",
            "staging",
            [],
            strategy="canary",
            previous_version="1.0",
        )
        with pytest.raises(
            RollbackError, match="unsupported rollback strategy 'canary'"
        ):
            orch._rollback_deployment(canary)


# ---------------------------------------------------------------------------
# Hooks execution tests
# ---------------------------------------------------------------------------


@pytest.mark.unit
class TestHooksExecution:
    """Test _execute_hooks."""

    def test_pre_deploy_hook_executed(self, tmp_path):
        marker = str(tmp_path / "pre_marker.txt")
        config_path = str(tmp_path / "deploy.json")
        envs = [
            _env_dict(
                "staging",
                "staging",
                "stage.local",
                pre_deploy_hooks=[f"touch {marker}"],
            )
        ]
        _write_json_config(config_path, envs)
        orch = DeploymentOrchestrator(config_path=config_path)
        dep = orch.create_deployment("app", "1.0", "staging", [])
        orch._execute_hooks(dep, "pre_deploy")
        assert os.path.exists(marker)

    def test_post_deploy_hook_executed(self, tmp_path):
        marker = str(tmp_path / "post_marker.txt")
        config_path = str(tmp_path / "deploy.json")
        envs = [
            _env_dict(
                "staging",
                "staging",
                "stage.local",
                post_deploy_hooks=[f"touch {marker}"],
            )
        ]
        _write_json_config(config_path, envs)
        orch = DeploymentOrchestrator(config_path=config_path)
        dep = orch.create_deployment("app", "1.0", "staging", [])
        orch._execute_hooks(dep, "post_deploy")
        assert os.path.exists(marker)

    def test_hook_failure_does_not_crash(self, tmp_path):
        config_path = str(tmp_path / "deploy.json")
        envs = [
            _env_dict(
                "staging",
                "staging",
                "stage.local",
                pre_deploy_hooks=["false"],  # 'false' command exits 1
            )
        ]
        _write_json_config(config_path, envs)
        orch = DeploymentOrchestrator(config_path=config_path)
        dep = orch.create_deployment("app", "1.0", "staging", [])
        # Should not raise
        orch._execute_hooks(dep, "pre_deploy")

    def test_hook_unknown_type_runs_nothing(self, tmp_path):
        orch = _orchestrator_with_env(tmp_path)
        dep = orch.create_deployment("app", "1.0", "staging", [])
        # unknown hook type should do nothing
        orch._execute_hooks(dep, "unknown_phase")


# ---------------------------------------------------------------------------
# manage_deployments convenience function
# ---------------------------------------------------------------------------


@pytest.mark.unit
class TestManageDeployments:
    """Test the manage_deployments convenience function."""

    def test_returns_orchestrator(self, tmp_path):
        config = str(tmp_path / "nonexistent.json")
        orch = manage_deployments(config)
        assert isinstance(orch, DeploymentOrchestrator)

    def test_none_config_uses_default(self):
        orch = manage_deployments(None)
        assert isinstance(orch, DeploymentOrchestrator)
        assert orch.config_path.endswith("deployment_config.yaml")
