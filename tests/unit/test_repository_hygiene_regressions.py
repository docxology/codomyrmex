"""Static regressions for repository metadata and documentation hygiene.

Covers .gitmodules integrity, removed dead documentation links, the npm-only
documentation lockfile, the Compose example build context, PAI package metadata
locations, and the trimmed CI workflow contract.
"""

from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

import pytest
import yaml

REPO_ROOT = Path(__file__).resolve().parents[2]


def _parse_submodule_paths(text: str) -> set[str]:
    return {
        match.group(1).strip()
        for match in re.finditer(r"^\s*path\s*=\s*(.+)$", text, re.MULTILINE)
    }


def test_gitmodules_declarations_match_actual_gitlinks():
    gitmodules = REPO_ROOT / ".gitmodules"
    assert gitmodules.is_file()
    declared = _parse_submodule_paths(gitmodules.read_text(encoding="utf-8"))
    assert declared, ".gitmodules should declare the real submodules"

    completed = subprocess.run(
        ["git", "ls-files", "-s"],
        cwd=REPO_ROOT,
        check=True,
        capture_output=True,
        text=True,
    )
    gitlinks = {
        line.split("\t", 1)[1]
        for line in completed.stdout.splitlines()
        if line.startswith("160000 ")
    }
    assert declared == gitlinks
    assert "src/codomyrmex/agents/openfang/vendor/openfang" not in declared
    assert "src/codomyrmex/git_analysis/vendor/gitnexus" not in declared


def test_docs_do_not_link_missing_docxology_repositories():
    missing = {
        "active-inference-sim-lab",
        "FEP_RL_VAE",
        "RxInferExamples.jl",
        "Active_Inference_for_Fun",
        "GLOSSOPETRAE",
        "Personal_AI_Infrastructure",
        "InsightSpike-AI",
        "cogames",
        "gastown",
        "gfacs",
        "OpenGauss",
    }
    roots = [
        REPO_ROOT / "docs" / "cognitive",
        REPO_ROOT / "docs" / "agents" / "open_gauss",
    ]
    repo_pattern = re.compile(r"https://github\.com/docxology/([A-Za-z0-9_.-]+)")
    offenders: list[str] = []
    for root in roots:
        for path in sorted(root.rglob("*.md")):
            text = path.read_text(encoding="utf-8")
            for match in repo_pattern.finditer(text):
                if match.group(1) in missing:
                    offenders.append(f"{path.relative_to(REPO_ROOT)}: {match.group(0)}")
    assert offenders == []


def _locked_version_satisfies_caret(
    version: str, minimum: tuple[int, int, int]
) -> bool:
    match = re.match(r"^(\d+)\.(\d+)\.(\d+)", version)
    assert match, f"unexpected version: {version}"
    return tuple(int(part) for part in match.groups()) >= minimum  # type: ignore[return-value]


def test_documentation_uses_npm_lock_with_manifest_satisfying_versions():
    docs_dir = REPO_ROOT / "src" / "codomyrmex" / "documentation"
    assert not (docs_dir / "bun.lock").exists()
    manifest = json.loads((docs_dir / "package.json").read_text(encoding="utf-8"))
    lock = json.loads((docs_dir / "package-lock.json").read_text(encoding="utf-8"))

    root_deps = lock["packages"][""]["dependencies"]
    for name, spec in manifest["dependencies"].items():
        assert root_deps.get(name) == spec, f"lock root spec mismatch for {name}"
        caret = re.match(r"^\^(\d+)\.(\d+)\.(\d+)$", spec)
        if not caret:
            continue
        entry = lock["packages"].get(f"node_modules/{name}")
        assert entry is not None, f"missing locked entry for {name}"
        minimum = tuple(int(part) for part in caret.groups())
        assert _locked_version_satisfies_caret(entry["version"], minimum), (
            f"{name} locked at {entry['version']} below {spec}"
        )


def test_compose_example_resolves_root_dockerfile_and_volume_directories():
    compose_path = REPO_ROOT / "config" / "examples" / "docker-compose.yml"
    compose = yaml.safe_load(compose_path.read_text(encoding="utf-8"))
    build = compose["services"]["codomyrmex"]["build"]
    resolved_dockerfile = (
        compose_path.parent / build["context"] / build["dockerfile"]
    ).resolve()
    root_dockerfile = (REPO_ROOT / "Dockerfile").resolve()
    assert resolved_dockerfile == root_dockerfile
    assert resolved_dockerfile.is_file()

    volumes = compose["services"]["codomyrmex"]["volumes"]
    host_paths = {
        (compose_path.parent / volume.split(":", 1)[0]).resolve() for volume in volumes
    }
    assert (REPO_ROOT / "data").resolve() in host_paths
    assert (REPO_ROOT / "output").resolve() in host_paths
    assert all(path.exists() for path in host_paths)

    readme = (compose_path.parent / "README.md").read_text(encoding="utf-8")
    assert "config/examples/docker-compose.yml" in readme


@pytest.mark.parametrize(
    ("relative_dir", "server_comment"),
    [
        (
            "src/codomyrmex/agents/pai/pm",
            "bun src/codomyrmex/agents/pai/pm/server.ts",
        ),
        (
            "src/codomyrmex/pai_pm/server",
            "bun src/codomyrmex/pai_pm/server/server.ts",
        ),
    ],
)
def test_pai_package_locations_and_server_commands_are_tracked(
    relative_dir: str, server_comment: str
):
    package_dir = REPO_ROOT / relative_dir
    manifest = json.loads((package_dir / "package.json").read_text(encoding="utf-8"))
    assert manifest["repository"]["directory"] == relative_dir
    assert (package_dir / "package.json").is_file()
    assert (package_dir / "server.ts").is_file()

    server_text = (package_dir / "server.ts").read_text(encoding="utf-8")
    assert server_comment in server_text
    assert "bun scripts/pai/pm/server.ts" not in server_text


def test_ci_workflow_trim_cache_and_timeout_contract():
    ci_path = REPO_ROOT / ".github" / "workflows" / "ci.yml"
    ci_text = ci_path.read_text(encoding="utf-8")
    ci = yaml.safe_load(ci_text)
    triggers = ci.get("on", ci.get(True))
    assert "schedule" in triggers
    assert "workflow_dispatch" in triggers
    assert "pull_request" in triggers
    assert "schedule" in ci["jobs"]["test-matrix"]["if"]
    assert "workflow_dispatch" in ci["jobs"]["test-matrix"]["if"]
    assert ci["jobs"]["coverage-gate"]["timeout-minutes"] == 60
    assert "hashFiles('uv.lock', 'pyproject.toml')" in ci_text

    integration = yaml.safe_load(
        (REPO_ROOT / ".github" / "workflows" / "ci-integration.yml").read_text(
            encoding="utf-8"
        )
    )
    assert "concurrency" in integration

    benchmarks = yaml.safe_load(
        (REPO_ROOT / ".github" / "workflows" / "benchmarks.yml").read_text(
            encoding="utf-8"
        )
    )
    benchmark_triggers = benchmarks.get("on", benchmarks.get(True))
    assert "pull_request" not in benchmark_triggers
