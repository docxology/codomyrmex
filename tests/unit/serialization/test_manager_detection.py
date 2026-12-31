"""Format detection and registered defaults for the serialization manager."""

import pytest

from codomyrmex.serialization import (
    SerializationError,
    SerializationFormat,
    SerializationManager,
    Serializer,
)


@pytest.mark.parametrize("codec", ["json", "yaml"])
def test_detects_structured_text_from_bytes_or_string(codec):
    original = {"name": "sample", "sequence": [1, 2, 3]}
    payload = SerializationManager().serialize(original, format=codec)
    assert isinstance(payload, bytes)
    manager = SerializationManager()
    assert manager.deserialize(payload) == original
    assert manager.deserialize(payload.decode("utf-8")) == original


def test_detection_uses_only_text_decoders_even_with_registered_defaults():
    manager = SerializationManager()
    manager.register_serializer("json", Serializer(SerializationFormat.PICKLE))
    manager.register_serializer("yaml", Serializer(SerializationFormat.PICKLE))
    assert manager.deserialize('{"count": 1}') == {"count": 1}
    assert manager.deserialize("count: 2") == {"count": 2}


@pytest.mark.parametrize("codec", ["json", "yaml"])
def test_explicit_text_names_do_not_inherit_a_pickle_default(codec):
    manager = SerializationManager()
    manager.register_serializer(codec, Serializer(SerializationFormat.PICKLE))
    original = {"count": 3}
    text = manager.serialize(original, format=codec)
    assert manager.deserialize(text, format=codec) == original
    assert manager.deserialize(text) == original
    binary = manager.serialize(original, format="pickle")
    with pytest.raises(SerializationError):
        manager.deserialize(binary, format=codec)


def test_legacy_pickle_text_is_only_read_as_text():
    # Protocol 0 encodes None as b"N.". It is also an ordinary YAML string.
    assert SerializationManager().deserialize(b"N.") == "N."


def test_yaml_scalar_and_malformed_text_are_distinct():
    manager = SerializationManager()
    assert manager.deserialize("plain text") == "plain text"
    with pytest.raises(SerializationError):
        manager.deserialize('{"unfinished": [')
    with pytest.raises(SerializationError):
        manager.deserialize(b"\xff")


def test_registered_yaml_serializer_uses_its_default_format():
    manager = SerializationManager()
    manager.register_serializer("settings", Serializer(SerializationFormat.YAML))
    assert manager.round_trip({"key": [1, 2]}, format="settings") == {"key": [1, 2]}


def test_registered_binary_serializer_uses_its_default_format():
    manager = SerializationManager()
    manager.register_serializer("archive", Serializer(SerializationFormat.PICKLE))
    assert manager.round_trip({"values": (1, 2)}, format="archive") == {
        "values": (1, 2)
    }


def test_binary_pickle_is_recognized_but_requires_explicit_selection():
    manager = SerializationManager()
    original = {"values": (1, 2)}
    payload = manager.serialize(original, format="pickle")
    with pytest.raises(SerializationError, match="pickle"):
        manager.deserialize(payload)
    assert manager.deserialize(payload, format="pickle") == original
