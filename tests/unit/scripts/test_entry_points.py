"""Exercise the portable launcher and the files referenced by the showcase."""

import json
import os
import subprocess
from pathlib import Path

import pytest
from tests.support.repo_paths import REPO_ROOT

pytestmark = pytest.mark.unit


@pytest.mark.skipif(os.name != "posix", reason="POSIX launcher")
def test_explorer_lists_scripts_without_bash_four(tmp_path):
    domain = tmp_path / "scripts" / "custom tools"
    domain.mkdir(parents=True)
    (domain / "a script.sh").touch()
    (domain / "other.py").touch()
    launcher = (REPO_ROOT / "start_here.sh").read_text(encoding="utf-8")
    # Only invoke the explorer. The main menu would install dependencies.
    definitions, sep, _ = launcher.rpartition('main "$@"')
    assert sep
    result = subprocess.run(
        ["/bin/bash", "-c", definitions + "\ndynamic_script_explorer"],
        input="1\n0\n0\n",
        cwd=tmp_path,
        env={**os.environ, "TERM": "xterm"},
        capture_output=True,
        text=True,
        timeout=10,
        check=True,
    )
    assert "custom tools" in result.stdout
    assert "a script.sh" in result.stdout
    assert "other.py" in result.stdout


def test_showcase_references_tracked_inputs():
    spec = REPO_ROOT / "examples" / "codomyrmex_showcase.json"
    files = []
    for scene in json.loads(spec.read_text(encoding="utf-8"))["scenes"]:
        image = scene.get("context", {}).get("background_image")
        if image:
            files.append(image)
        for chunk in scene.get("chunks", []):
            for action in chunk["actions"]:
                if action["type"] == "open_file":
                    files.append(action["params"]["path"])
    assert files
    for file in files:
        assert not Path(file).is_absolute()
        assert (REPO_ROOT / file).resolve().is_relative_to(REPO_ROOT)
        assert (REPO_ROOT / file).is_file()
