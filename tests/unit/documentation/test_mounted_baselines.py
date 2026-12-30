"""Exercise the Pages workflow's Bash entry points and mounted-link policy."""

from __future__ import annotations

import hashlib
import json
import os
import runpy
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path
from urllib.request import HTTPRedirectHandler, Request

import pytest
import yaml
from scripts.documentation.select_link_baseline import first_parent
from tests.support.isolated_git import isolated_git_repo
from tests.support.repo_paths import REPO_ROOT

pytestmark = pytest.mark.unit
_WORKFLOW = REPO_ROOT / ".github/workflows/documentation.yml"
_POLICY = REPO_ROOT / "scripts/documentation/check_mounted_navigation.py"
_METADATA_ROOT = "https://api.github.com/repos/docxology/codomyrmex"
_BROKEN = '<a href="/codomyrmex/missing/">Missing</a>'


def test_baseline_selector_imported_from_this_checkout():
    script = REPO_ROOT / "scripts/documentation/select_link_baseline.py"
    assert Path(first_parent.__code__.co_filename).resolve() == script.resolve()


def _run_step(tmp_path: Path, job: str, step_id: str, **inputs: str):
    if sys.platform == "win32" or not shutil.which("bash"):
        pytest.skip("The Pages workflow runs on Ubuntu with Bash")
    steps = yaml.safe_load(_WORKFLOW.read_text(encoding="utf-8"))["jobs"][job]["steps"]
    script = next(step["run"] for step in steps if step.get("id") == step_id)
    return subprocess.run(
        ["bash", "-c", script],
        cwd=tmp_path,
        env={
            "PATH": os.pathsep.join(
                (str(Path(sys.executable).parent), os.environ["PATH"])
            ),
            "RUNNER_TEMP": str(tmp_path),
            "GITHUB_OUTPUT": str(tmp_path / "output"),
            "GITHUB_STEP_SUMMARY": str(tmp_path / "summary"),
            **inputs,
        },
        timeout=45,
        capture_output=True,
        text=True,
        check=False,
    )


@pytest.fixture(scope="module")
def metadata_request(tmp_path_factory):
    tmp_path = tmp_path_factory.mktemp("metadata-transport")
    result = _run_step(tmp_path, "link-checker", "metadata_transport")
    assert result.returncode == 0, result.stderr
    return runpy.run_path(str(tmp_path / "metadata_transport.py"))["metadata_request"]


@pytest.mark.parametrize(
    "endpoint",
    [
        "",
        "/deployments?environment=github-pages&per_page=100&page=2",
        "/deployments/123/statuses?per_page=100&page=2",
        "/actions/workflows/documentation.yml",
        "/actions/runs/456",
        "/actions/jobs/789",
        "/actions/runs/456/artifacts?per_page=100&page=2",
    ],
)
def test_metadata_request_authenticates_protected_endpoints(metadata_request, endpoint):
    url = _METADATA_ROOT + endpoint
    token = "fixture"

    request = metadata_request(url, token)

    assert isinstance(request, Request)
    assert request.full_url == url
    assert request.get_method() == "GET"
    if request.get_header("Authorization") != f"Bearer {token}":
        pytest.fail("Metadata request is missing the expected bearer header")


@pytest.mark.parametrize(
    "url",
    [
        "https://api.github.com.example.invalid/repos/docxology/codomyrmex/deployments",
        "https://example.invalid/repos/docxology/codomyrmex/deployments",
        "https://api.github.com/repos/docxology/codomyrmex-sibling/deployments",
        "https://api.github.com/repos/other/codomyrmex/deployments",
        "http://api.github.com/repos/docxology/codomyrmex/deployments",
        "https://api.github.com:443/repos/docxology/codomyrmex/deployments",
        "https://user@api.github.com/repos/docxology/codomyrmex/deployments",
        f"{_METADATA_ROOT}/deployments#fragment",
        f"{_METADATA_ROOT}/deployments#",
        f"{_METADATA_ROOT}/%64eployments",
        f"{_METADATA_ROOT}/deployments/%31/statuses",
        f"{_METADATA_ROOT}/deployments/../issues",
        f"{_METADATA_ROOT}/deploy\tments",
        f" {_METADATA_ROOT}/deployments",
        f"{_METADATA_ROOT}/issues",
        f"{_METADATA_ROOT}/actions/workflows/other.yml",
        f"{_METADATA_ROOT}/actions/artifacts/456/zip",
        f"{_METADATA_ROOT}/actions/runs/456/logs",
    ],
)
def test_metadata_request_rejects_untrusted_urls(metadata_request, url):
    with pytest.raises(ValueError):
        metadata_request(url, "fixture")


@pytest.mark.parametrize(
    "destination",
    [
        f"{_METADATA_ROOT}/deployments?page=2",
        "https://example.invalid/redirect",
    ],
    ids=["same-origin", "cross-origin"],
)
def test_urllib_redirect_drops_metadata_bearer(metadata_request, destination):
    request = metadata_request(f"{_METADATA_ROOT}/deployments", "fixture")
    assert request.has_header("Authorization")

    redirected = HTTPRedirectHandler().redirect_request(
        request, None, 302, "Found", {}, destination
    )

    assert redirected.full_url == destination
    assert not redirected.has_header("Authorization")


@pytest.mark.parametrize(("event", "expected"), [("pull_request", "a"), ("push", "b")])
def test_protected_checkout_uses_event_parent_not_candidate(tmp_path, event, expected):
    result = _run_step(
        tmp_path,
        "protected-base",
        "source",
        GITHUB_EVENT_NAME=event,
        GITHUB_BASE_REF="main",
        GITHUB_REF="refs/heads/main",
        GITHUB_SHA="c" * 40,
        PR_BASE="a" * 40,
        BEFORE="b" * 40,
    )
    assert result.returncode == 0, result.stderr
    assert (tmp_path / "output").read_text().strip() == "sha=" + expected * 40


@pytest.mark.parametrize("before", ["", "main", "0" * 40, "a" * 39, "g" * 40, "b" * 41])
def test_missing_push_parent_cannot_use_current_commit(tmp_path, before):
    result = _run_step(
        tmp_path,
        "protected-base",
        "source",
        GITHUB_EVENT_NAME="push",
        GITHUB_REF="refs/heads/main",
        GITHUB_SHA="c" * 40,
        BEFORE=before,
    )
    assert result.returncode != 0
    assert not (tmp_path / "output").exists()


@pytest.mark.skipif(not shutil.which("ruby"), reason="Pages runner requires Ruby/Psych")
def test_build_recipe_comes_from_clean_checkout(tmp_path):
    workflow = tmp_path / ".github/workflows/documentation.yml"
    workflow.parent.mkdir(parents=True)
    protected = yaml.safe_load(_WORKFLOW.read_text(encoding="utf-8"))
    protected["env"]["NODE_VERSION"] = "24"
    workflow.write_text(yaml.safe_dump(protected), encoding="utf-8")
    docs = tmp_path / "src/codomyrmex/documentation"
    docs.mkdir(parents=True)
    module = docs.parent / "example"
    module.mkdir()
    (module / "README.md").write_text("Protected readme")
    result = _run_step(tmp_path, "protected-base", "recipe")
    assert result.returncode == 0, result.stderr
    assert (tmp_path / "output").read_text().strip() == "node=24"
    subprocess.run(
        ["bash", "-eo", "pipefail", str(tmp_path / "aggregate.sh")],
        cwd=tmp_path,
        check=True,
    )
    assert (docs / "docs/modules/example/README.md").read_text() == "Protected readme"
    # A missing recipe must stop the job, never retry using the candidate recipe.
    del protected["jobs"]["build-documentation"]
    workflow.write_text(yaml.safe_dump(protected), encoding="utf-8")
    assert _run_step(tmp_path, "protected-base", "recipe").returncode != 0


def test_publication_ancestry_excludes_merged_side_branch(tmp_path, monkeypatch):
    isolated_git_repo(tmp_path, monkeypatch)

    def git(*args: str) -> str:
        return subprocess.check_output(
            [
                "git",
                "-c",
                "user.name=Test",
                "-c",
                "user.email=test@example.invalid",
                *args,
            ],
            text=True,
        ).strip()

    initial = git("rev-parse", "HEAD")
    tree = git("rev-parse", "HEAD^{tree}")
    parent = git("commit-tree", tree, "-p", initial, "-m", "main")
    side = git("commit-tree", tree, "-p", initial, "-m", "side")
    merge = git("commit-tree", tree, "-p", parent, "-p", side, "-m", "merge")
    assert first_parent(merge) == [merge, parent, initial]


def _archive(path: Path, page: str) -> str:
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("index.html", page)
    return hashlib.sha256(path.read_bytes()).hexdigest()


@pytest.mark.parametrize(
    ("base", "published", "candidate", "corrupt", "verdicts"),
    [
        ("", "", "", None, ("passed", "passed")),
        (_BROKEN, _BROKEN, _BROKEN, None, ("passed", "passed")),
        ("", _BROKEN, _BROKEN, None, ("failed", "passed")),
        (_BROKEN, "", _BROKEN, None, ("passed", "failed")),
        ("", "", "", "protected", ("unverified", "passed")),
        ("", "", "", "published", ("passed", "unverified")),
    ],
)
def test_both_archives_are_mandatory(
    tmp_path, base, published, candidate, corrupt, verdicts
):
    shutil.copyfile(_POLICY, tmp_path / _POLICY.name)
    (tmp_path / "build").mkdir()
    (tmp_path / "build/index.html").write_text(candidate)
    (tmp_path / "base-archive").mkdir()
    archive = tmp_path / "base-archive/site.zip"
    publication = tmp_path / "published.zip"
    digest = _archive(archive, base)
    published_digest = _archive(publication, published)
    if corrupt:
        (archive if corrupt == "protected" else publication).write_bytes(b"changed")
    result = _run_step(
        tmp_path,
        "link-checker",
        "regressions",
        BASE_SHA="a" * 40,
        GITHUB_SHA="b" * 40,
        BASE_DIGEST=digest,
        PUBLISHED_SHA="c" * 40,
        PUBLISHED_DIGEST="sha256:" + published_digest,
    )
    assert (result.returncode == 0) == (verdicts == ("passed", "passed")), result.stderr
    if shutil.which("jq"):
        health = _run_step(
            tmp_path, "link-checker", "health", BASE_SHA="a" * 40, GITHUB_SHA="b" * 40
        )
        assert health.returncode == 0, health.stderr
        assert (tmp_path / "output").read_text().splitlines() == [
            "health=broken links present" if candidate else "health=healthy",
            f"occurrences={int(bool(candidate))}",
            f"destinations={int(bool(candidate))}",
        ]
    for name, verdict in zip(("protected", "published"), verdicts, strict=True):
        report = json.loads((tmp_path / f"link-audit-{name}.json").read_text())
        assert report["regression"] == verdict
        if verdict == "unverified":
            assert "digest does not match" in report["diagnostic_error"]
        if verdict == "failed":
            assert (
                report["new_or_increased_findings"][0]["destination"]
                == "/codomyrmex/missing/"
            )
