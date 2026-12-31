"""Regression tests for configuration state across successive public calls."""

import json
import os
import stat
from pathlib import Path

import pytest
import yaml

from codomyrmex.config_management.core.config_loader import ConfigurationManager
from codomyrmex.config_management.monitoring.config_monitor import ConfigurationMonitor

pytestmark = pytest.mark.unit


def test_save_to_current_directory_and_reload_defaults(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    manager = ConfigurationManager(config_dir=str(tmp_path / "config"))
    defaults = {"nested": {"label": "original"}}
    loaded = manager.load_configuration("savecase", defaults=defaults)
    defaults["nested"]["label"] = "changed"
    loaded.set_value("nested.label", "edited")

    assert manager.reload_configuration("savecase")
    assert manager.save_configuration("savecase", "out.yaml")
    assert yaml.safe_load(Path("out.yaml").read_text()) == {
        "nested": {"label": "original"}
    }


@pytest.mark.parametrize("filename", ["out.json", "nested/out.json"])
def test_failed_conversion_preserves_previous_file_and_mode(
    tmp_path, monkeypatch, filename
):
    monkeypatch.chdir(tmp_path)
    manager = ConfigurationManager(config_dir=str(tmp_path))
    source = tmp_path / "dated.yaml"
    source.write_text("name: sample\ndate: 2026-12-29\n")
    config = manager.load_configuration("conversioncase", [source.name])
    out = Path(filename)
    out.parent.mkdir(exist_ok=True)
    original = b'{"previous": true}\n'
    out.write_bytes(original)
    out.chmod(0o640)
    mode = stat.S_IMODE(out.stat().st_mode)
    entries = set(out.parent.iterdir())

    assert not manager.save_configuration("conversioncase", filename, format="json")
    assert out.read_bytes() == original
    assert stat.S_IMODE(out.stat().st_mode) == mode
    assert set(out.parent.iterdir()) == entries

    config.set_value("date", "2026-12-29")
    assert manager.save_configuration("conversioncase", filename, format="json")
    assert json.loads(out.read_bytes()) == config.data
    assert stat.S_IMODE(out.stat().st_mode) == mode
    assert set(out.parent.iterdir()) == entries


def test_reload_replays_layers_and_schema(tmp_path, monkeypatch):
    manager = ConfigurationManager(config_dir=str(tmp_path))
    schema = tmp_path / "schema.json"
    schema.write_text('{"title": "original"}')
    sources = ["a, b.json", "late.json"]
    (tmp_path / sources[0]).write_text('{"nested": {"file": 1}}')
    monkeypatch.setenv("REPLAYCASE_NESTED__MODE", "first")
    manager.load_configuration(
        "replaycase",
        sources=sources,
        schema_path=str(schema),
        defaults={"nested": {"key": "default"}},
    )
    sources.clear()
    (tmp_path / "late.json").write_text('{"nested": {"late": true}}')
    (tmp_path / "a, b.json").write_text('{"nested": {"file": 2}}')
    schema.write_text('{"title": "updated"}')
    monkeypatch.setenv("REPLAYCASE_NESTED__MODE", "second")

    assert manager.reload_configuration("replaycase")
    config = manager.get_configuration("replaycase")
    assert config is not None and config.schema is not None
    assert config.schema.title == "updated"
    assert config.data["nested"] == {
        "key": "default",
        "file": 2,
        "late": True,
        "mode": "second",
    }


def test_failed_reload_preserves_previous_inputs_and_values(tmp_path):
    manager = ConfigurationManager(config_dir=str(tmp_path))
    source = tmp_path / "selected.json"
    source.write_text('{"v": 1}')
    initial = manager.load_configuration("recoverycase", [source.name])
    source.unlink()
    assert not manager.reload_configuration("recoverycase")
    assert manager.get_configuration("recoverycase") is initial
    source.write_text('{"v": 2}')
    assert manager.reload_configuration("recoverycase")
    assert manager.configurations["recoverycase"].data["v"] == 2


@pytest.mark.parametrize(
    ("filename", "broken"),
    [
        ("selected.json", '{"v":'),
        ("selected.json", "[]"),
        ("selected.yaml", "v: ["),
        ("selected.yaml", ""),
        ("schema.json", '{"type":'),
        ("schema.json", '{"type": "unknown"}'),
        ("schema.json", None),
    ],
)
def test_layered_reload_only_publishes_complete_inputs(tmp_path, filename, broken):
    manager = ConfigurationManager(config_dir=str(tmp_path))
    source = tmp_path / (
        "selected.yaml" if filename.endswith(".yaml") else "selected.json"
    )
    schema = tmp_path / "schema.json"
    schema.write_text('{"title": "original"}')
    source.write_text('{"v": 2}')
    config = manager.load_configuration(
        "layercase",
        [source.name, "late.json"],
        schema_path=str(schema),
        defaults={"v": 1, "keep": "original"},
    )
    damaged = tmp_path / filename
    if broken is None:
        damaged.unlink()
    else:
        damaged.write_text(broken)
    (tmp_path / "late.json").write_text('{"late": true}')
    assert not manager.reload_configuration("layercase")
    assert manager.get_configuration("layercase") is config
    assert config.data == {"v": 2, "keep": "original"}
    assert config.schema is not None and config.schema.title == "original"

    schema.write_text('{"title": "repaired"}')
    source.write_text('{"v": 3}')
    assert manager.reload_configuration("layercase")
    repaired = manager.get_configuration("layercase")
    assert repaired is not None
    assert repaired.data == {"v": 3, "keep": "original", "late": True}
    assert repaired.schema is not None and repaired.schema.title == "repaired"


def test_reload_keeps_validation_warnings_nonfatal(tmp_path):
    manager = ConfigurationManager(config_dir=str(tmp_path))
    schema = tmp_path / "schema.json"
    schema.write_text('{"required": ["missing"]}')
    manager.load_configuration(
        "warningcase", schema_path=str(schema), defaults={"v": 1}
    )
    assert manager.reload_configuration("warningcase")
    assert manager.configurations["warningcase"].validate()


def test_unreadable_input_preserves_live_config_and_monitor_history(tmp_path):
    manager = ConfigurationManager(config_dir=str(tmp_path))
    monitor = ConfigurationMonitor(str(tmp_path))
    source = tmp_path / "settings.json"
    source.write_text('{"v": 2}')
    config = manager.load_configuration("filecase", [source.name], defaults={"v": 1})
    created = monitor.detect_config_changes([str(source)])
    baseline = monitor.monitoring_dir / "config_hashes.json"
    original = baseline.read_bytes()
    # Opening a directory as a file fails even with elevated permissions.
    source.unlink()
    source.mkdir()
    assert not manager.reload_configuration("filecase")
    assert manager.get_configuration("filecase") is config
    assert config.data["v"] == 2
    with pytest.raises(OSError):
        monitor.detect_config_changes([str(source)])
    assert monitor.get_recent_changes() == created
    assert baseline.read_bytes() == original
    source.rmdir()
    source.write_text('{"v": 3}')
    assert manager.reload_configuration("filecase")
    assert manager.configurations["filecase"].data["v"] == 3
    (modified,) = monitor.detect_config_changes([str(source)])
    assert modified.change_type == "modified"
    assert modified.previous_hash == created[0].current_hash


def test_monitor_tracks_only_observed_changes_across_instances(tmp_path):
    first = tmp_path / "first.json"
    other = tmp_path / "other.json"
    first.write_text("{}")
    other.write_text("{}")
    monitor = ConfigurationMonitor(str(tmp_path))
    created, _ = monitor.detect_config_changes([str(first), str(other)])
    assert created.change_type == "created"
    assert created.current_hash == monitor.calculate_file_hash(str(first))

    monitor = ConfigurationMonitor(str(tmp_path))
    assert not monitor.detect_config_changes([str(first)])
    first.write_text('{"v": 2}')
    (modified,) = monitor.detect_config_changes([str(first)])
    assert modified.change_type == "modified"
    assert modified.previous_hash == created.current_hash
    assert modified.current_hash == monitor.calculate_file_hash(str(first))
    first.unlink()
    (deleted,) = monitor.detect_config_changes([str(first)])
    assert deleted.change_type == "deleted"
    assert deleted.previous_hash == modified.current_hash
    assert not monitor.detect_config_changes([str(first), str(other)])
    store = monitor.monitoring_dir / "config_hashes.json"
    assert set(json.loads(store.read_text())) == {str(other)}
    first.write_text("{}")
    (recreated,) = monitor.detect_config_changes([str(first)])
    assert recreated.change_type == "created"


@pytest.mark.skipif(os.name != "posix", reason="requires POSIX directory permissions")
def test_monitor_preserves_baseline_when_parent_is_inaccessible(tmp_path):
    protected = tmp_path / "protected"
    protected.mkdir()
    selected = protected / "config.json"
    sibling = tmp_path / "sibling.json"
    paths = [str(sibling), str(selected)]
    for file in (sibling, selected):
        file.write_text("{}")
    monitor = ConfigurationMonitor(str(tmp_path))
    created = monitor.detect_config_changes(paths)
    baseline = monitor.monitoring_dir / "config_hashes.json"
    original = baseline.read_bytes()
    for file in (sibling, selected):
        file.write_text('{"changed": true}')
    mode = stat.S_IMODE(protected.stat().st_mode)
    protected.chmod(0)
    try:
        if os.access(protected, os.X_OK):
            pytest.skip("requires a runner without directory permission overrides")
        with pytest.raises(PermissionError):
            monitor.detect_config_changes(paths)
        assert baseline.read_bytes() == original
        assert monitor.get_recent_changes() == created
    finally:
        protected.chmod(mode)
    modified = monitor.detect_config_changes(paths)
    assert [c.change_type for c in modified] == ["modified", "modified"]
    assert [c.previous_hash for c in modified] == [c.current_hash for c in created]


@pytest.mark.parametrize(
    "invalid",
    [
        b'{"a":',
        b"[]",
        b'{"bad": null}',
        b'{"a": "invalid"}',
        b'{"a":"' + b"0" * 64 + b'","a":"' + b"1" * 64 + b'"}',
    ],
)
def test_partial_scan_does_not_replace_an_invalid_baseline(tmp_path, invalid):
    config = tmp_path / "file.yaml"
    config.write_text("value: 1")
    monitor = ConfigurationMonitor(str(tmp_path))
    monitor.monitoring_dir.mkdir()
    baseline = monitor.monitoring_dir / "config_hashes.json"
    baseline.write_bytes(invalid)
    with pytest.raises(ValueError, match="hash store"):
        monitor.detect_config_changes([str(config)])
    assert baseline.read_bytes() == invalid
    assert monitor.get_recent_changes() == []


def test_helper_references_share_state_only_within_the_same_home(tmp_path, monkeypatch):
    from codomyrmex.config_management import encrypt_configuration, manage_secrets

    def select_home(home):
        for variable in ("HOME", "USERPROFILE"):
            monkeypatch.setenv(variable, str(home))

    select_home(tmp_path)
    stored = manage_secrets("store", name="example", value="blue")
    assert manage_secrets("get", secret_id=stored) == "blue"
    source = {"color": "green", "size": 3}
    wrapped = encrypt_configuration(source, ["color"])
    assert source["color"] == "green" and wrapped["size"] == 3
    prefix, reference = wrapped["color"].split(":", 1)
    assert prefix == "encrypted"
    assert manage_secrets("get", secret_id=reference) == "green"
    select_home(tmp_path / "other")
    assert manage_secrets("get", secret_id=stored) is None
    select_home(tmp_path)
    assert manage_secrets("delete", secret_id=stored)
    assert manage_secrets("get", secret_id=stored) is None
    assert manage_secrets("delete", secret_id=reference)
