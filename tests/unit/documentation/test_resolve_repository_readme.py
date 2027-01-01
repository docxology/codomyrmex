"""Tests for the Docusaurus repository-link resolver."""

from __future__ import annotations

import json
import shutil
import subprocess

import pytest
from tests.support.repo_paths import REPO_ROOT

RESOLVER = "src/codomyrmex/documentation/scripts/resolve-repository-readme.cjs"
SOURCE = "src/codomyrmex/documentation/docs/modules/autograd/api_specification.md"


def _resolve(requests: list[dict[str, str]]) -> list[str | None]:
    node = shutil.which("node")
    if node is None:
        pytest.skip("node is required to execute the Docusaurus link resolver")
    script = """
const path = require('node:path');
const resolver = require(process.argv[1])(path.resolve('src/codomyrmex/documentation'));
const requests = JSON.parse(process.argv[2]);
process.stdout.write(JSON.stringify(requests.map(({url, sourceFilePath}) => resolver({url, sourceFilePath}) ?? null)));
"""
    completed = subprocess.run(
        [node, "-e", script, str(REPO_ROOT / RESOLVER), json.dumps(requests)],
        cwd=REPO_ROOT,
        check=True,
        capture_output=True,
        text=True,
    )
    return json.loads(completed.stdout)


@pytest.mark.unit
def test_relative_links_to_repository_files_outside_docs_use_github_urls() -> None:
    urls = [
        "../../../../../../docs/modules/autograd/SPEC.md#h",
        "../../../../../../src/codomyrmex/autograd/PAI.md",
        "../../../../../../docs/modules/autograd/missing.md",
        "./api_specification.md",
    ]
    results = _resolve([{"url": url, "sourceFilePath": SOURCE} for url in urls])
    assert results == [
        "https://github.com/docxology/codomyrmex/blob/main/docs/modules/autograd/SPEC.md#h",
        "https://github.com/docxology/codomyrmex/blob/main/src/codomyrmex/autograd/PAI.md",
        None,
        None,
    ]


@pytest.mark.unit
def test_reference_readme_links_keep_existing_github_rewrite() -> None:
    results = _resolve(
        [
            {
                "url": "../../../../../../src/codomyrmex/README.md#overview",
                "sourceFilePath": SOURCE,
            },
            {
                "url": "../../../../../../docs/modules/autograd/README.md",
                "sourceFilePath": SOURCE,
            },
        ]
    )
    assert results == [
        "https://github.com/docxology/codomyrmex/blob/main/src/codomyrmex/README.md#overview",
        None,
    ]
