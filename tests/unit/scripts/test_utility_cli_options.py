"""Offline command-line regressions using disposable inputs and real output files."""

import bz2
import errno
import gzip
import json
import os
import re
import subprocess
import sys

import pytest
from tests.support.repo_paths import REPO_ROOT, SRC_ROOT

pytestmark = pytest.mark.unit


def _run(root, script, *args, expected=0, pythonpath=None, python_args=()):
    env = {
        **os.environ,
        "PYTHONPATH": pythonpath or os.pathsep.join((str(SRC_ROOT), str(REPO_ROOT))),
        "HOME": str(root),
        "USERPROFILE": str(root),
    }
    result = subprocess.run(
        [sys.executable, *python_args, REPO_ROOT / "scripts" / script, *args],
        cwd=root,
        env=env,
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    assert result.returncode == expected, result.stdout + result.stderr
    return result


@pytest.mark.parametrize(
    ("fmt", "extension", "reader"), [("gzip", ".gz", gzip), ("bz2", ".bz2", bz2)]
)
def test_compression_round_trip(tmp_path, fmt, extension, reader):
    original = tmp_path / "sample.txt"
    content = b"example data" * 50
    original.write_bytes(content)
    script = "compression/compress_utils.py"
    _run(tmp_path, script, "compress", original, "--format", fmt)
    compressed = tmp_path / ("sample.txt" + extension)
    assert reader.decompress(compressed.read_bytes()) == content
    restored = tmp_path / "restored.txt"
    _run(tmp_path, script, "decompress", compressed, "--output", restored)
    assert restored.read_bytes() == content


@pytest.mark.parametrize(
    ("fmt", "suffix", "codec"), [("gzip", ".gz", gzip), ("bz2", ".bz2", bz2)]
)
def test_compression_requires_explicit_replacement(tmp_path, fmt, suffix, codec):
    folder = tmp_path / "files"
    folder.mkdir()
    source = folder / "notes.txt"
    archive = folder / ("notes.txt" + suffix)
    source.write_bytes(b"newer local edits")
    previous = codec.compress(b"prior archive")
    archive.write_bytes(previous)
    command = ("compression/compress_utils.py", "compress", source, "--format", fmt)

    for output in ((), ("--output", archive)):
        result = _run(tmp_path, *command, *output, expected=1)
        assert "--overwrite" in result.stderr
        assert archive.read_bytes() == previous
        assert set(folder.iterdir()) == {archive, source}

    _run(tmp_path, *command, "--overwrite")
    assert codec.decompress(archive.read_bytes()) == b"newer local edits"
    assert source.read_bytes() == b"newer local edits"
    assert set(folder.iterdir()) == {archive, source}


def test_gzip_helper_preserves_existing_output_and_reports_final_size(tmp_path):
    from scripts.compression.compress_utils import compress_gzip

    source = tmp_path / "empty"
    source.touch()
    archive = tmp_path / "empty.gz"
    archive.write_bytes(b"previous version")
    with pytest.raises(FileExistsError, match="--overwrite"):
        compress_gzip(source)
    assert archive.read_bytes() == b"previous version"

    result = compress_gzip(source, overwrite=True)
    assert gzip.decompress(archive.read_bytes()) == b""
    assert result == {
        "output": str(archive),
        "original_size": 0,
        "compressed_size": archive.stat().st_size,
        "ratio": 0,
    }
    assert set(tmp_path.iterdir()) == {source, archive}


@pytest.mark.parametrize(("fmt", "suffix"), [("gzip", ".gz"), ("bz2", ".bz2")])
def test_compression_rejects_linked_outputs_and_input_aliases(tmp_path, fmt, suffix):
    folder = tmp_path / "files"
    folder.mkdir()
    source = folder / "notes.txt"
    source.write_bytes(b"original source")
    edits = folder / "edits.txt"
    edits.write_bytes(b"unrelated data")
    linked = folder / ("notes.txt" + suffix)
    linked.symlink_to(edits)
    dangling = folder / "dangling"
    dangling.symlink_to(folder / "absent")
    other = folder / "other"
    other.write_bytes(b"shared data")
    shared = folder / "shared"
    shared.hardlink_to(other)
    alias = folder / "alias"
    alias.hardlink_to(source)
    command = ("compression/compress_utils.py", "compress", source, "--format", fmt)
    before = set(folder.iterdir())

    for args in (
        (),
        ("--overwrite",),
        ("--output", dangling, "--overwrite"),
        ("--output", shared, "--overwrite"),
        ("--output", source, "--overwrite"),
        ("--output", alias, "--overwrite"),
        ("--output", folder, "--overwrite"),
    ):
        result = _run(tmp_path, *command, *args, expected=1)
        assert "Compression failed" in result.stderr
        assert linked.is_symlink() and linked.samefile(edits)
        assert edits.read_bytes() == b"unrelated data"
        assert dangling.is_symlink() and not dangling.exists()
        assert shared.samefile(other) and other.read_bytes() == b"shared data"
        assert alias.samefile(source) and source.read_bytes() == b"original source"
        assert set(folder.iterdir()) == before


@pytest.mark.parametrize("overwrite", [False, True])
def test_archive_created_during_staging_is_preserved(tmp_path, overwrite):
    from scripts.compression.compress_utils import _staged_output

    source = tmp_path / "notes.txt"
    source.write_bytes(b"notes")
    archive = tmp_path / "notes.txt.gz"
    with pytest.raises(FileExistsError):
        with _staged_output(source, archive, overwrite=overwrite) as staged:
            staged.write(gzip.compress(b"notes"))
            assert not archive.exists()
            archive.write_bytes(b"another writer")
    assert archive.read_bytes() == b"another writer"
    assert set(tmp_path.iterdir()) == {source, archive}


@pytest.mark.parametrize("change", ["file", "symlink", "hardlink"])
def test_archive_replacement_rechecks_destination_before_publish(tmp_path, change):
    from scripts.compression.compress_utils import _staged_output

    source = tmp_path / "notes.txt"
    source.write_bytes(b"notes")
    archive = tmp_path / "notes.txt.gz"
    archive.write_bytes(b"previous archive")
    saved = tmp_path / "saved"
    with pytest.raises((FileExistsError, ValueError)):
        with _staged_output(source, archive, overwrite=True) as staged:
            staged.write(gzip.compress(b"notes"))
            assert archive.read_bytes() == b"previous archive"
            if change == "hardlink":
                saved.hardlink_to(archive)
            else:
                archive.rename(saved)
                if change == "symlink":
                    archive.symlink_to(saved)
                else:
                    archive.write_bytes(b"another writer")
    assert saved.read_bytes() == b"previous archive"
    if change == "file":
        assert archive.read_bytes() == b"another writer"
    else:
        assert archive.samefile(saved)
        assert archive.is_symlink() == (change == "symlink")
    assert set(tmp_path.iterdir()) == {source, archive, saved}


@pytest.mark.skipif(os.name != "posix", reason="Requires POSIX file size limits")
@pytest.mark.parametrize(("fmt", "suffix"), [("gzip", ".gz"), ("bz2", ".bz2")])
def test_compression_write_failure_never_publishes_partial_data(tmp_path, fmt, suffix):
    folder = tmp_path / "files"
    folder.mkdir()
    source = folder / "notes.txt"
    source.write_bytes(bytes(range(256)) * 100)
    archive = folder / ("notes.txt" + suffix)
    archive.write_bytes(b"prior archive")
    command = ("compression/compress_utils.py", "compress", source, "--format", fmt)
    # Restrict only the CLI child. A real short write or final flush must
    # fail even for the buffered codecs, without signalling the test runner.
    limited = """
import resource
import runpy
import signal
import sys

signal.signal(signal.SIGXFSZ, signal.SIG_IGN)
_, hard = resource.getrlimit(resource.RLIMIT_FSIZE)
resource.setrlimit(resource.RLIMIT_FSIZE, (32, hard))
sys.argv = sys.argv[1:]
runpy.run_path(sys.argv[0], run_name="__main__")
"""
    for args in (("--overwrite",), ("--output", folder / "new.archive")):
        result = _run(
            tmp_path, *command, *args, expected=1, python_args=("-B", "-c", limited)
        )
        assert f"Compression failed: [Errno {errno.EFBIG}]" in result.stderr
        assert archive.read_bytes() == b"prior archive"
        assert source.read_bytes() == bytes(range(256)) * 100
        assert set(folder.iterdir()) == {archive, source}


@pytest.mark.parametrize(("suffix", "codec"), [(".gz", gzip), (".bz2", bz2)])
def test_decompression_preserves_existing_files_by_default(tmp_path, suffix, codec):
    folder = tmp_path / "files"
    folder.mkdir()
    archive = folder / ("notes.txt" + suffix)
    destination = folder / "notes.txt"
    archive.write_bytes(codec.compress(b"archived version"))
    destination.write_bytes(b"newer local edits")
    script = "compression/compress_utils.py"

    for output in ((), ("--output", destination)):
        result = _run(tmp_path, script, "decompress", archive, *output, expected=1)
        assert "--overwrite" in result.stderr
        assert destination.read_bytes() == b"newer local edits"
        assert set(folder.iterdir()) == {archive, destination}

    _run(tmp_path, script, "decompress", archive, "--overwrite")
    assert destination.read_bytes() == b"archived version"
    assert set(folder.iterdir()) == {archive, destination}


@pytest.mark.parametrize(("suffix", "codec"), [(".gz", gzip), (".bz2", bz2)])
def test_truncated_archive_never_publishes_partial_output(tmp_path, suffix, codec):
    folder = tmp_path / "files"
    folder.mkdir()
    archive = folder / ("notes.txt" + suffix)
    destination = folder / "notes.txt"
    # Several copy buffers can be decoded before the missing trailer is read.
    truncated = codec.compress(b"substantial content" * 100_000)[:-5]
    archive.write_bytes(truncated)
    destination.write_bytes(b"newer local edits")
    script = "compression/compress_utils.py"

    for output in (("--overwrite",), ("--output", folder / "new.txt")):
        result = _run(tmp_path, script, "decompress", archive, *output, expected=1)
        assert "Decompression failed" in result.stderr
        assert destination.read_bytes() == b"newer local edits"
        assert archive.read_bytes() == truncated
        assert set(folder.iterdir()) == {archive, destination}


def test_overwrite_never_replaces_input_or_follows_output_links(tmp_path):
    archive = tmp_path / "notes.gz"
    encoded = gzip.compress(b"old")
    archive.write_bytes(encoded)
    edits = tmp_path / "edits.txt"
    edits.write_bytes(b"new")
    link = tmp_path / "notes"
    link.symlink_to(edits)
    script = "compression/compress_utils.py"

    for destination in (archive, link):
        _run(
            tmp_path,
            script,
            "decompress",
            archive,
            "--output",
            destination,
            "--overwrite",
            expected=1,
        )
        assert archive.read_bytes() == encoded
        assert link.is_symlink() and edits.read_bytes() == b"new"


def test_documentation_json_round_trips(tmp_path):
    source = tmp_path / "example.py"
    source.write_text("def greet(name):\n    return name\n", encoding="utf-8")
    script = "documentation/doc_generator.py"
    run = _run(tmp_path, script, source, "--format", "json")
    data = json.loads(run.stdout)
    assert data["functions"][0]["args"] == ["name"]
    _run(tmp_path, script, source, "--format", "json", "--output", "docs")
    saved = tmp_path / "docs" / "example.json"
    assert json.loads(saved.read_text(encoding="utf-8")) == data
    assert not saved.with_suffix(".md").exists()


def test_json_keeps_same_named_modules_separate(tmp_path):
    source = tmp_path / "src"
    for name in ("first", "second"):
        module = source / name / "config.py"
        module.parent.mkdir(parents=True)
        module.write_text(f'"""{name}"""\n', encoding="utf-8")
    _run(
        tmp_path,
        "documentation/doc_generator.py",
        source,
        "--format",
        "json",
        "--output",
        "docs",
    )
    for name in ("first", "second"):
        saved = tmp_path / "docs" / name / "config.json"
        assert json.loads(saved.read_text(encoding="utf-8"))["docstring"] == name


def test_json_only_replaces_matching_documents_on_request(tmp_path):
    source = tmp_path / "module.py"
    original = '"""first"""\nclass Example:\n    def run(self): pass\ndef f(x): pass\n'
    source.write_text(original, encoding="utf-8")
    output = tmp_path / "docs"
    saved = output / "module.json"
    command = ("documentation/doc_generator.py", source, "-f", "json", "-o", output)
    _run(tmp_path, *command)
    previous = saved.read_bytes()
    source.write_bytes(b'"""second"""\n')

    refused = _run(tmp_path, *command, expected=1)
    assert str(saved) in refused.stderr and "--overwrite" in refused.stderr
    assert saved.read_bytes() == previous
    _run(tmp_path, *command, "--overwrite")
    assert json.loads(saved.read_bytes())["docstring"] == "second"

    for unrelated in (
        b'{"owner": "keep me"}\n',
        previous.replace(b'"module"', b'"different"'),
        previous.replace(b'"args"', b'"notes"'),
        b"unfinished edits",
    ):
        saved.write_bytes(unrelated)
        refused = _run(tmp_path, *command, "--overwrite", expected=1)
        assert str(saved) in refused.stderr
        assert saved.read_bytes() == unrelated
        assert set(output.iterdir()) == {saved}
    assert source.read_bytes() == b'"""second"""\n'


@pytest.mark.parametrize("link_at", ["ancestor", "root", "descendant"])
def test_json_does_not_create_directories_through_links(tmp_path, link_at):
    source = tmp_path / "src"
    module = source / "first" / "nested" / "config.py"
    module.parent.mkdir(parents=True)
    module.write_bytes(b'"""original"""\n')
    outside = tmp_path / "outside"
    outside.mkdir()
    output = tmp_path / "build" / "docs"
    link = {
        "ancestor": output.parent,
        "root": output,
        "descendant": output / "first",
    }[link_at]
    link.parent.mkdir(parents=True, exist_ok=True)
    link.symlink_to(outside, target_is_directory=True)
    result = _run(
        tmp_path,
        "documentation/doc_generator.py",
        source,
        "-f",
        "json",
        "-o",
        output,
        "--overwrite",
        expected=1,
    )
    assert str(output / "first" / "nested" / "config.json") in result.stderr
    assert link.is_symlink() and link.samefile(outside)
    assert not list(outside.iterdir())
    assert module.read_bytes() == b'"""original"""\n'


def test_json_preserves_linked_files_and_input_aliases(tmp_path):
    source = tmp_path / "src"
    source.mkdir()
    module = source / "config.py"
    module.write_bytes(b'"""source"""\n')
    output = tmp_path / "docs"
    saved = output / "config.json"
    script = "documentation/doc_generator.py"
    options = ("-f", "json", "-o", output, "--overwrite")
    _run(tmp_path, script, source, *options)
    previous = saved.read_bytes()
    sentinel = tmp_path / "other.json"
    saved.rename(sentinel)
    missing = tmp_path / "absent"
    for target in (module, sentinel, missing):
        saved.symlink_to(target)
        result = _run(tmp_path, script, source, *options, expected=1)
        assert str(saved) in result.stderr
        assert saved.is_symlink() and saved.readlink() == target
        saved.unlink()
    for target in (module, sentinel):
        saved.hardlink_to(target)
        result = _run(tmp_path, script, source, *options, expected=1)
        assert str(saved) in result.stderr
        assert saved.samefile(target)
        saved.unlink()
    assert not missing.exists()
    assert sentinel.read_bytes() == previous
    assert module.read_bytes() == b'"""source"""\n'
    assert not list(output.iterdir())

    # A different discovered input can point back at an otherwise valid
    # singly linked destination. Refuse it before publishing any module.
    saved.write_bytes(previous)
    module.write_bytes(b'"""changed"""\n')
    alias = source / "later.py"
    alias.symlink_to(saved)
    for target in (source, saved):
        result = _run(tmp_path, script, target, *options, expected=1)
        assert str(saved) in result.stderr and "input" in result.stderr.lower()
        assert alias.samefile(saved) and saved.read_bytes() == previous
        assert set(output.iterdir()) == {saved}
    assert module.read_bytes() == b'"""changed"""\n'


def test_json_refuses_parent_traversal_and_nested_repository_output(tmp_path):
    source = tmp_path / "src"
    module = source / "part" / "config.py"
    module.parent.mkdir(parents=True)
    module.write_bytes(b"pass\n")
    output = tmp_path / "docs"
    nested = output / "part"
    nested.mkdir(parents=True)
    marker = nested / ".git"
    marker.write_bytes(b"gitdir: ../metadata\n")
    outside = tmp_path / "outside"
    for root in (output, output / ".." / outside.name, output / ".git"):
        result = _run(
            tmp_path,
            "documentation/doc_generator.py",
            source,
            "-f",
            "json",
            "-o",
            root,
            expected=1,
        )
        assert "config.json" in result.stderr
        assert set(output.iterdir()) == {nested}
        assert set(nested.iterdir()) == {marker}
        assert marker.read_bytes() == b"gitdir: ../metadata\n"
        assert not outside.exists()


def test_json_rejects_ambiguous_case_before_creating_output(tmp_path):
    source = tmp_path / "src"
    source.mkdir()
    (source / "Config.py").write_bytes(b'"""upper"""\n')
    other = source / "config.py"
    if other.exists():
        pytest.skip("Requires two distinct case variants in the source tree")
    other.write_bytes(b'"""lower"""\n')
    output = tmp_path / "docs"
    result = _run(
        tmp_path,
        "documentation/doc_generator.py",
        source,
        "-f",
        "json",
        "-o",
        output,
        expected=1,
    )
    assert str(output / "config.json") in result.stderr
    assert not output.exists()


def test_json_checks_all_destinations_before_publishing(tmp_path):
    source = tmp_path / "src"
    source.mkdir()
    (source / "a.py").write_bytes(b'"""first"""\n')
    (source / "z.py").write_bytes(b'"""last"""\n')
    output = tmp_path / "docs"
    output.mkdir()
    occupied = output / "z.json"
    command = ("documentation/doc_generator.py", source, "-f", "json", "-o", output)
    occupied.write_bytes(b"unrelated edits")
    result = _run(tmp_path, *command, expected=1)
    assert str(occupied) in result.stderr
    assert occupied.read_bytes() == b"unrelated edits"
    assert set(output.iterdir()) == {occupied}
    occupied.unlink()
    occupied.mkdir()
    result = _run(tmp_path, *command, "--overwrite", expected=1)
    assert str(occupied) in result.stderr
    assert occupied.is_dir() and set(output.iterdir()) == {occupied}
    occupied.rmdir()
    # z.json would need to be both a generated file and a directory.
    (source / "z.json").mkdir()
    (source / "z.json" / "child.py").write_bytes(b"pass\n")
    result = _run(tmp_path, *command, "--overwrite", expected=1)
    assert str(occupied) in result.stderr
    assert not list(output.iterdir())


@pytest.mark.skipif(os.name != "posix", reason="Requires POSIX file size limits")
def test_json_write_failure_leaves_no_partial_output(tmp_path):
    source = tmp_path / "module.py"
    source.write_bytes(b'"""first"""\n')
    output = tmp_path / "docs"
    saved = output / "module.json"
    command = ("documentation/doc_generator.py", source, "-f", "json", "-o", output)
    _run(tmp_path, *command)
    previous = saved.read_bytes()
    contents = b'"""' + b"documentation" * 1000 + b'"""\n'
    source.write_bytes(contents)
    limited = """
import resource, runpy, signal, sys
signal.signal(signal.SIGXFSZ, signal.SIG_IGN)
_, hard = resource.getrlimit(resource.RLIMIT_FSIZE)
resource.setrlimit(resource.RLIMIT_FSIZE, (32, hard))
sys.argv = sys.argv[1:]
runpy.run_path(sys.argv[0], run_name="__main__")
"""
    for exists in (True, False):
        result = _run(
            tmp_path,
            *command,
            "--overwrite",
            expected=1,
            python_args=("-B", "-c", limited),
        )
        assert str(saved) in result.stderr and f"[Errno {errno.EFBIG}]" in result.stderr
        assert source.read_bytes() == contents
        if exists:
            assert saved.read_bytes() == previous
            assert set(output.iterdir()) == {saved}
            saved.unlink()
        else:
            assert not list(output.iterdir())


@pytest.mark.parametrize("change", ["arrival", "replacement", "edit", "link"])
def test_json_staging_preserves_concurrent_changes(tmp_path, change):
    from scripts.documentation.doc_generator import _stage_json

    saved = tmp_path / "module.json"
    previous = None
    if change != "arrival":
        saved.write_bytes(b"prior")
        previous = saved.lstat()
    other = tmp_path / "other"
    with pytest.raises(FileExistsError):
        with _stage_json(tmp_path, saved, previous) as staged:
            staged.write("complete")
            if change == "replacement":
                saved.rename(other)
            if change == "link":
                other.hardlink_to(saved)
            else:
                saved.write_bytes(b"newer edits")
    if change in ("replacement", "link"):
        assert other.read_bytes() == b"prior"
        assert set(tmp_path.iterdir()) == {saved, other}
    else:
        assert set(tmp_path.iterdir()) == {saved}
    assert saved.read_bytes() == (b"prior" if change == "link" else b"newer edits")


@pytest.mark.skipif(os.name != "posix", reason="Requires directory descriptors")
def test_json_parent_redirect_during_staging_aborts_and_cleans_up(tmp_path):
    from scripts.documentation.doc_generator import _stage_json

    output = tmp_path / "docs"
    original = tmp_path / "original"
    outside = tmp_path / "outside"
    outside.mkdir()
    saved = output / "module.json"
    with pytest.raises((OSError, ValueError)):
        with _stage_json(output, saved, None) as staged:
            staged.write("complete")
            output.rename(original)
            output.symlink_to(outside, target_is_directory=True)
    assert output.is_symlink() and output.samefile(outside)
    assert not list(outside.iterdir())
    assert not list(original.iterdir())


def test_json_stdout_list_and_overwrite_modes_are_read_only(tmp_path):
    source = tmp_path / "sample.py"
    source.write_bytes(b"def greet(): pass\n")
    output = tmp_path / "docs"
    script = "documentation/doc_generator.py"
    options = ("-f", "json", "-o", output)
    listed = _run(tmp_path, script, source, *options, "--list")
    assert json.loads(listed.stdout) == [
        "Module: sample.py",
        "  Function: sample.py:greet",
    ]
    assert "--overwrite" in _run(tmp_path, script, "--help").stdout
    for args in (("-f", "json"), ("-o", output), (*options, "--list")):
        refused = _run(tmp_path, script, source, *args, "--overwrite", expected=2)
        assert "--overwrite" in refused.stderr
    _run(tmp_path, script, source, *options, "--overw", expected=2)
    assert not output.exists()
    assert source.read_bytes() == b"def greet(): pass\n"


def test_pretty_changes_json_layout(tmp_path):
    source = tmp_path / "data.csv"
    source.write_text("value\n42\n", encoding="utf-8")
    script = "serialization/convert_data.py"
    _run(tmp_path, script, source, "flat.json")
    _run(tmp_path, script, source, "pretty.json", "--pretty")
    flat = (tmp_path / "flat.json").read_text(encoding="utf-8")
    pretty = (tmp_path / "pretty.json").read_text(encoding="utf-8")
    assert json.loads(pretty) == json.loads(flat) == [{"value": "42"}]
    assert "\n" in pretty and "\n" not in flat


def test_time_format_selects_one_value(tmp_path):
    result = _run(tmp_path, "utils/general_utils.py", "time", "--format", "date")
    assert re.fullmatch(r"\d{4}-\d{2}-\d{2}", result.stdout.strip())


def test_ci_provider_and_output_sections(tmp_path):
    workflows = tmp_path / ".github" / "workflows"
    workflows.mkdir(parents=True)
    (workflows / "test.yml").write_text("name: Checks\non: push\n", encoding="utf-8")
    (workflows / "another.yaml").write_text(
        "name: Other checks\non: [push, pull_request]\n", encoding="utf-8"
    )
    (tmp_path / ".gitlab-ci.yml").touch()
    script = "ci_cd_automation/ci_status.py"
    listed = _run(tmp_path, script, "--list-workflows", "--provider", "github")
    assert "Checks" in listed.stdout and "Triggers: push\n" in listed.stdout
    assert "Triggers: push, pull_request" in listed.stdout
    assert "GitLab" not in listed.stdout and "Current context" not in listed.stdout
    other = _run(tmp_path, script, "--list-workflows", "--provider", "gitlab")
    assert "GitLab" in other.stdout and "Checks" not in other.stdout
    context = _run(tmp_path, script, "--context")
    assert "Configurations" not in context.stdout
    assert "Running" in context.stdout


def test_profile_limits_rows(tmp_path):
    run = _run(tmp_path, "performance/profile_module.py", "--demo", "--top", "1")
    rows = [
        line for line in run.stdout.splitlines() if re.match(r"\s+\d+\s+\d+\.", line)
    ]
    assert len(rows) == 1, run.stdout


def test_direct_sair_generation_uses_custom_rules_without_checkout_on_path(tmp_path):
    output = tmp_path / "cheatsheets" / "rules.txt"
    _run(
        tmp_path,
        "sair/run_sair.py",
        "generate",
        "--bundle",
        "baseline",
        "structural",
        "--rule",
        "first custom rule",
        "--rule",
        "second custom rule",
        "--output",
        output,
        pythonpath=str(SRC_ROOT),
    )
    content = output.read_text(encoding="utf-8")
    assert content.split("### KEY RULES\n", 1)[1].splitlines() == [
        "- first custom rule",
        "- second custom rule",
    ]


@pytest.mark.parametrize(
    ("script", "flag"),
    [
        ("documentation/audit_documentation.py", "--fix"),
        ("orchestrator/workflows/dependency_check.py", "--update"),
        ("concurrency/examples/basic_usage.py", "--skip-redis"),
    ],
)
def test_unimplemented_options_are_rejected(tmp_path, script, flag):
    result = _run(tmp_path, script, flag, expected=2)
    assert flag in result.stderr


def test_audio_preview_uses_voice_and_rate(tmp_path):
    run = _run(
        tmp_path,
        "audio/orchestrate.py",
        "--dry-run",
        "--voice",
        "example-voice",
        "--rate",
        "1.25",
    )
    assert re.search(r"Voice:\s+example-voice", run.stdout)
    assert re.search(r"Rate/Pitch/Vol:\s+1\.25 /", run.stdout)
    assert "Dry run complete" in run.stdout


@pytest.mark.parametrize("module", ["video", "multimodal"])
@pytest.mark.parametrize("absolute", [True, False])
def test_media_preview_uses_output_dir(tmp_path, module, absolute):
    target = tmp_path / "local results"
    value = target if absolute else target.name
    run = _run(tmp_path, f"{module}/orchestrate.py", "--dry-run", "--output-dir", value)
    assert str(target.resolve()) in run.stdout
    assert "Dry run complete" in run.stdout
    assert not target.exists()


@pytest.mark.parametrize("simulate", [True, False])
def test_telemetry_records_one_real_error_span(tmp_path, simulate):
    pytest.importorskip("opentelemetry.sdk.trace")
    # A fresh interpreter isolates OpenTelemetry's process-wide tracer provider.
    program = """
import json
import sys
from opentelemetry import trace
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from codomyrmex.telemetry import TraceContext
from scripts.telemetry.examples.basic_usage import TelemetryScript

TraceContext.initialize(service_name="local-test")
exporter = InMemorySpanExporter()
trace.get_tracer_provider().add_span_processor(SimpleSpanProcessor(exporter))
script = TelemetryScript()
args = script.create_parser().parse_args(sys.argv[1:])
script.config = script.load_config(args)
result = script.run(args, script.config)
print(json.dumps({
    "simulated": result["simulated_errors"],
    "spans": [
        [span.name, span.status.status_code.name, [event.name for event in span.events]]
        for span in exporter.get_finished_spans()
        if span.name.startswith("test_span_")
    ],
}))
"""
    flags = ["--num-spans", "2", "--nested-depth", "0", "--no-save"]
    if simulate:
        flags.append("--simulate-errors")
    result = subprocess.run(
        [sys.executable, "-c", program, *flags],
        cwd=tmp_path,
        env={
            **os.environ,
            "PYTHONPATH": os.pathsep.join((str(SRC_ROOT), str(REPO_ROOT))),
            "HOME": str(tmp_path),
            "OTEL_TRACES_SAMPLER": "always_on",
        },
        capture_output=True,
        text=True,
        check=True,
        timeout=30,
    )
    report = json.loads(result.stdout.splitlines()[-1])
    first = (
        ["test_span_0", "ERROR", ["exception"]]
        if simulate
        else ["test_span_0", "UNSET", []]
    )
    assert report == {
        "simulated": int(simulate),
        "spans": [first, ["test_span_1", "UNSET", []]],
    }
