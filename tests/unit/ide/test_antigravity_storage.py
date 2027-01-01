"""Artifact and relay storage under caller-selected temporary roots."""

import os

import pytest

from codomyrmex.ide.antigravity.agent_relay import AgentRelay
from codomyrmex.ide.antigravity.client import AntigravityClient
from codomyrmex.ide.antigravity.models import ArtifactError


def test_context_uses_only_the_newly_scanned_conversation(tmp_path):
    first = tmp_path / "first"
    first.mkdir()
    (first / "task.md").write_text("# First")
    client = AntigravityClient(artifact_dir=str(tmp_path))
    assert client.connect()
    current = client.get_context()
    assert current is not None
    assert (current.task_name, current.task_status) == ("Current Task", "Active")
    (tmp_path / "second").mkdir()
    assert client.switch_conversation("second")
    empty = client.get_context()
    assert empty is not None and empty.task_name is None and empty.task_status is None
    client.create_artifact("task", "# Second", artifact_type="task")
    active = client.get_context()
    assert active is not None and active.task_status == "Active"
    assert client.delete_artifact("task")
    cleared = client.get_context()
    assert cleared is not None and cleared.task_status is None


@pytest.mark.parametrize(
    "name", ["", ".", "..", "one/two", "one\\two", "C:name", "bad\x00name"]
)
def test_names_are_single_components(tmp_path, name):
    root = tmp_path / "artifacts"
    conversation = root / "current"
    conversation.mkdir(parents=True)
    client = AntigravityClient(artifact_dir=str(root))
    assert client.connect()
    assert not client.switch_conversation(name)
    assert client.get_conversation_id() == "current"
    with pytest.raises(ArtifactError):
        client.get_artifact(name)
    with pytest.raises(ArtifactError):
        client.create_artifact(name, "content")
    with pytest.raises(ArtifactError):
        client.update_artifact(name, "content")
    with pytest.raises(ArtifactError):
        client.delete_artifact(name)
    assert not list(conversation.iterdir())

    with pytest.raises(ValueError):
        AgentRelay(name, relay_dir=tmp_path / "channels")
    assert not (tmp_path / "channels").exists()


def test_valid_names_remain_usable(tmp_path):
    root = tmp_path / "artifacts"
    (root / "current").mkdir(parents=True)
    client = AntigravityClient(artifact_dir=str(root))
    assert client.connect()
    client.create_artifact("notes.v2", "one")
    client.update_artifact("notes.v2", "two")
    artifact = client.get_artifact("notes.v2")
    assert artifact is not None and artifact["content"] == "two"
    assert client.delete_artifact("notes.v2")
    relay = AgentRelay("test.v2-a_1", relay_dir=tmp_path / "relay")
    relay.post_message("local", "message")
    assert relay.poll_messages()[0].content == "message"


@pytest.mark.skipif(os.name != "posix", reason="Requires local symlinks")
def test_linked_artifacts_conversations_and_channels_are_ignored(tmp_path):
    root = tmp_path / "artifacts"
    current = root / "current"
    current.mkdir(parents=True)
    other = tmp_path / "other"
    other.mkdir()
    note = other / "note.md"
    note.write_text("original")
    (root / "linked").symlink_to(other, target_is_directory=True)
    (current / "task.md").symlink_to(note)

    client = AntigravityClient(artifact_dir=str(root))
    assert client.connect()
    assert client.get_conversation_id() == "current"
    assert client.list_artifacts() == []
    assert not client.switch_conversation("linked")
    with pytest.raises(ArtifactError):
        client.update_artifact("task", "edit")
    with pytest.raises(ArtifactError):
        client.get_artifact("task")
    with pytest.raises(ArtifactError):
        client.delete_artifact("task")

    with pytest.raises(ValueError):
        AgentRelay("linked", relay_dir=root)
    relay = AgentRelay("new", relay_dir=root)
    path = relay.messages_path
    path.unlink()
    path.symlink_to(note)
    with pytest.raises(ValueError):
        relay.post_message("local", "message")
    assert AgentRelay.list_channels(root) == []
    assert note.read_text() == "original"


def test_absolute_names_cannot_address_a_sibling_directory(tmp_path):
    root = tmp_path / "artifacts"
    (root / "current").mkdir(parents=True)
    client = AntigravityClient(artifact_dir=str(root))
    assert client.connect()
    name = str(tmp_path / "outside")
    assert not client.switch_conversation(name)
    with pytest.raises(ArtifactError):
        client.create_artifact(name, "new")
    with pytest.raises(ValueError):
        AgentRelay(name, relay_dir=tmp_path / "relay")
    assert not (tmp_path / "outside.md").exists()
    assert not (tmp_path / "outside").exists()


@pytest.mark.skipif(os.name != "posix", reason="Requires local symlinks")
def test_replaced_channel_is_rechecked_for_reads_and_writes(tmp_path):
    relay = AgentRelay("channel", relay_dir=tmp_path / "relay")
    other = tmp_path / "other"
    other.mkdir()
    messages = other / "messages.jsonl"
    messages.write_text("unchanged")
    relay.channel_dir.rename(tmp_path / "original")
    relay.channel_dir.symlink_to(other, target_is_directory=True)
    with pytest.raises(ValueError):
        relay.post_message("local", "message")
    with pytest.raises(ValueError):
        relay.poll_messages()
    assert messages.read_text() == "unchanged"
