"""Bind a mounted-documentation baseline to an authenticated Pages release."""

import argparse
import hashlib
import json
import os
import re
import subprocess
import tempfile
from datetime import datetime
from pathlib import Path, PurePosixPath
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, urlencode, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

REPOSITORY = "docxology/codomyrmex"
API_ROOT = f"https://api.github.com/repos/{REPOSITORY}"
WORKFLOW = ".github/workflows/documentation.yml"
PAGES_URL = "https://docxology.github.io/codomyrmex/"
SHA = re.compile(r"[0-9a-f]{40}")
DIGEST = re.compile(r"sha256:[0-9a-f]{64}")
JOB_URL = re.compile(rf"https://github\.com/{REPOSITORY}/actions/runs/(\d+)/job/(\d+)")
NEXT_PAGE = re.compile(r'<([^>]+)>;\s*rel="next"')
ARCHIVE_STORAGE_SUFFIXES = (".blob.core.windows.net", ".githubusercontent.com")
MODULE_DOCS = {
    "README.md",
    "CHANGELOG.md",
    "API_SPECIFICATION.md",
    "MCP_TOOL_SPECIFICATION.md",
    "USAGE_EXAMPLES.md",
    "SECURITY.md",
}
BUILD_INPUTS = {
    WORKFLOW,
    "pyproject.toml",
    "uv.lock",
    "uv.toml",
    ".python-version",
    ".npmrc",
    ".node-version",
    ".gitattributes",
    ".gitmodules",
    ".gitignore",
}


class BaselineError(ValueError):
    """The protected baseline could not be authenticated."""


class GitHubArchiveRedirect(HTTPRedirectHandler):
    """Only follow the archive redirect to approved HTTPS storage domains."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        target = urlsplit(newurl)
        if (
            not re.fullmatch(
                rf"{re.escape(API_ROOT)}/actions/artifacts/[1-9][0-9]*/zip",
                req.full_url,
            )
            or target.scheme != "https"
            or target.username is not None
            or not (target.hostname or "").endswith(ARCHIVE_STORAGE_SUFFIXES)
        ):
            raise BaselineError(
                "GitHub redirected outside the expected archive transport"
            )
        redirected = super().redirect_request(req, fp, code, msg, headers, newurl)
        if redirected is not None:
            redirected.remove_header("Authorization")
        return redirected


def api_request(url):
    return Request(
        url,
        headers={
            "User-Agent": "Codomyrmex mounted documentation check",
            "Accept": "application/vnd.github+json",
            "Cache-Control": "no-cache",
        },
    )


def public_request(url):
    return build_opener(GitHubArchiveRedirect()).open(api_request(url), timeout=30)


def archive_request(artifact, token):
    if type(artifact) is not int or artifact < 1:
        raise BaselineError("The selected artifact has no valid GitHub identifier")
    if not re.fullmatch(r"[A-Za-z0-9._~+/=-]+", token):
        raise BaselineError(
            "GitHub Actions read credentials are unavailable for the protected archive"
        )
    request = api_request(f"{API_ROOT}/actions/artifacts/{artifact}/zip")
    request.add_unredirected_header("Authorization", f"Bearer {token}")
    return build_opener(GitHubArchiveRedirect()).open(request, timeout=30)


def timestamp(row):
    value = datetime.fromisoformat(row["created_at"])
    if value.utcoffset() is None:
        raise BaselineError("GitHub metadata lacks an authoritative timestamp")
    return value, row["id"]


def affects_build(name):
    path = PurePosixPath(name)
    if name in BUILD_INPUTS or (len(path.parts) == 1 and path.suffix == ".md"):
        return True
    if name.startswith(
        ("docs/", "scripts/documentation/", "src/codomyrmex/documentation/")
    ):
        return True
    if name.startswith("scripts/validate_manuscript_") and path.suffix == ".py":
        return True
    return name.startswith("src/codomyrmex/") and (
        path.name in MODULE_DOCS or (len(path.parts) > 3 and path.parts[3] == "docs")
    )


def first_parent(base):
    shallow = subprocess.check_output(
        ["git", "rev-parse", "--is-shallow-repository"], text=True
    ).strip()
    if shallow != "false":
        raise BaselineError(
            "Protected-base ancestry requires complete checkout history"
        )
    result = subprocess.check_output(
        ["git", "rev-list", "--first-parent", base], text=True
    ).splitlines()
    if not result or result[0] != base:
        raise BaselineError("Protected-base ancestry could not be verified")
    return result


def changed_paths(older, base):
    raw = subprocess.check_output(
        ["git", "diff", "--name-only", "--no-renames", "-z", older, base, "--"]
    )
    return (item.decode() for item in raw.split(b"\0") if item)


def api(path, *, params=(), paginate=False):
    query = dict(params)
    pages = []
    if paginate:
        query.setdefault("per_page", 100)
        query["page"] = 1
    try:
        while True:
            suffix = "?" + urlencode(query) if query else ""
            with public_request(API_ROOT + path + suffix) as response:
                data = json.load(response)
                if not paginate:
                    return data
                pages.append(data)
                next_page = NEXT_PAGE.search(response.headers.get("Link", ""))
            if not next_page:
                return pages
            query["page"] += 1
            if parse_qs(urlsplit(next_page[1]).query).get("page") != [
                str(query["page"])
            ]:
                raise BaselineError(
                    f"GitHub supplied an unexpected next page for {path}"
                )
    except HTTPError as error:
        raise BaselineError(
            f"GitHub provenance metadata unavailable for {path} (HTTP {error.code})"
        ) from None
    except (OSError, URLError, json.JSONDecodeError):
        raise BaselineError(
            f"GitHub provenance metadata unavailable for {path}"
        ) from None


def published_status(get, deployments):
    for deployment in sorted(deployments, key=timestamp, reverse=True):
        pages = get(f"/deployments/{deployment['id']}/statuses", paginate=True)
        successful = [
            record for page in pages for record in page if record["state"] == "success"
        ]
        if successful:
            return deployment, max(successful, key=timestamp)
    return None


def exact_deployments(get, sha=None):
    params = [("environment", "github-pages"), ("per_page", 100)]
    if sha:
        params.append(("sha", sha))
    pages = get("/deployments", params=params, paginate=True)
    return [
        row for page in pages for row in page if row["environment"] == "github-pages"
    ]


def select_release(base, get, ancestry, changes):
    exact = exact_deployments(get, base)
    if any(row["sha"] != base for row in exact):
        raise BaselineError(
            "GitHub returned a deployment outside the exact protected source query"
        )
    selection = published_status(get, exact)
    if selection:
        return selection, 0
    published = exact_deployments(get)
    by_sha = {}
    for deployment in published:
        by_sha.setdefault(deployment["sha"], []).append(deployment)
    for distance, ancestor in enumerate(ancestry(base)):
        if distance == 0 or ancestor not in by_sha:
            continue
        selection = published_status(get, by_sha[ancestor])
        if selection:
            if any(affects_build(name) for name in changes(ancestor, base)):
                raise BaselineError(
                    "Documentation build inputs changed after the nearest published ancestor"
                )
            return selection, distance
    raise BaselineError(
        "No successful Pages deployment on the verified protected first-parent history"
    )


def authenticate(get, deployment, status):
    if status["environment_url"] != PAGES_URL:
        raise BaselineError(
            "The selected deployment did not publish the expected Pages mount"
        )
    match = JOB_URL.fullmatch(status.get("log_url") or "")
    if not match:
        raise BaselineError(
            "The selected deployment lacks an own-repository workflow job"
        )
    run_id, job_id = map(int, match.groups())
    repo = get("")
    workflow = get("/actions/workflows/documentation.yml")
    run = get(f"/actions/runs/{run_id}")
    target = deployment["sha"]
    if (
        run["id"] != run_id
        or run["workflow_id"] != workflow["id"]
        or run["path"] != WORKFLOW
        or run["head_branch"] != "main"
        or run["event"] != "push"
        or run["head_sha"] != target
        or run["repository"]["id"] != repo["id"]
        or run["head_repository"]["id"] != repo["id"]
        or run["head_repository"]["full_name"] != REPOSITORY
    ):
        raise BaselineError(
            "The selected deployment is not bound to this repository's main documentation run"
        )
    job = get(f"/actions/jobs/{job_id}")
    if (
        job["id"] != job_id
        or job["run_id"] != run_id
        or job["head_sha"] != target
        or job["name"] != "Deploy Documentation"
        or job["conclusion"] != "success"
        or job["run_attempt"] != run["run_attempt"]
    ):
        raise BaselineError(
            "The selected Pages job does not match the successful documentation run attempt"
        )
    pages = get(f"/actions/runs/{run_id}/artifacts", paginate=True)
    selected = [
        row
        for page in pages
        for row in page["artifacts"]
        if row["name"] == "documentation-build"
    ]
    if len(selected) != 1 or selected[0]["expired"]:
        raise BaselineError(
            "The newest published documentation build archive is missing, expired or ambiguous"
        )
    (artifact,) = selected
    receipt = artifact["workflow_run"]
    started = datetime.fromisoformat(job["started_at"])
    if (
        receipt["head_sha"] != target
        or receipt["id"] != run_id
        or receipt["head_branch"] != "main"
        or receipt["repository_id"] != repo["id"]
        or receipt["head_repository_id"] != repo["id"]
        or not DIGEST.fullmatch(artifact.get("digest") or "")
        or not 0 < artifact["size_in_bytes"] <= 20 * 1024 * 1024
        or not timestamp(artifact)[0] <= started <= timestamp(status)[0]
    ):
        raise BaselineError(
            "The documentation archive is not authenticated by the selected deployment"
        )
    return {
        "published_sha": target,
        "deployment": deployment["id"],
        "published_at": status["created_at"],
        "run": run_id,
        "publish_job": job_id,
        "artifact": artifact["id"],
        "digest": artifact["digest"],
        "bytes": artifact["size_in_bytes"],
    }


def select(base, get=api, ancestry=first_parent, changes=changed_paths):
    if not SHA.fullmatch(base):
        raise BaselineError("The protected base must be a full Git SHA")
    (deployment, status), distance = select_release(base, get, ancestry, changes)
    return {"protected_sha": base, "first_parent_distance": distance} | authenticate(
        get, deployment, status
    )


def download(binding, target, token):
    with tempfile.TemporaryDirectory(
        dir=target.parent, prefix="link-baseline-"
    ) as temp:
        archive = Path(temp) / "artifact.zip"
        remaining = binding["bytes"]
        digest = hashlib.sha256()
        try:
            with (
                archive_request(binding["artifact"], token) as response,
                archive.open("xb") as output,
            ):
                while part := response.read(min(remaining + 1, 256 * 1024)):
                    remaining -= len(part)
                    if remaining < 0:
                        break
                    digest.update(part)
                    output.write(part)
        except HTTPError as error:
            raise BaselineError(
                f"The selected protected archive could not be downloaded (HTTP {error.code})"
            ) from None
        except (OSError, URLError):
            raise BaselineError(
                "The selected protected archive could not be downloaded"
            ) from None
        if remaining != 0:
            raise BaselineError(
                "The selected published archive could not be downloaded in full"
            )
        if "sha256:" + digest.hexdigest() != binding["digest"]:
            raise BaselineError("The selected published archive digest does not match")
        archive.replace(target)


def main():
    archive_token = os.environ.pop("DOCUMENTATION_ARCHIVE_TOKEN", "")
    parser = argparse.ArgumentParser(
        description="Select an authenticated protected Pages baseline."
    )
    parser.add_argument("--base", required=True)
    parser.add_argument("--archive", type=Path)
    parser.add_argument("--provenance", type=Path, required=True)
    args = parser.parse_args()
    try:
        binding = select(args.base)
        if args.archive:
            download(binding, args.archive, archive_token)
        args.provenance.write_text(json.dumps(binding, indent=2) + "\n")
        print(json.dumps(binding, indent=2))
    except (
        OSError,
        subprocess.CalledProcessError,
        KeyError,
        TypeError,
        ValueError,
    ) as error:
        raise SystemExit(f"Protected baseline unverified: {error}") from None


if __name__ == "__main__":
    main()
