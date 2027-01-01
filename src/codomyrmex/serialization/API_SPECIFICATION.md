# serialization - API Specification

**Version**: v1.1.9 | **Status**: Active | **Last Updated**: February 2026

## Overview

The serialization module provides data serialization and deserialization utilities supporting JSON, YAML, TOML, pickle, and MessagePack formats.

## Classes

### Serializer

Multi-format data serializer.

```python
from codomyrmex.serialization import Serializer
```

#### Constructor

```python
Serializer(default_format: SerializationFormat = SerializationFormat.JSON)
```

| Parameter | Type | Default | Description |
| --- | --- | --- | --- |
| `default_format` | `SerializationFormat` | `SerializationFormat.JSON` | Format used when a call does not pass one: `JSON`, `PICKLE` or `YAML` (`from codomyrmex.serialization import SerializationFormat`) |

#### Methods

##### serialize

```python
def serialize(obj: Any, format: SerializationFormat | None = None) -> bytes
```

Serialize an object to bytes.

| Parameter | Type | Description |
| --- | --- | --- |
| `obj` | `Any` | Object to serialize |
| `format` | `SerializationFormat \| None` | Format for this call (default: `default_format`) |

**Returns**: `bytes` - Serialized data

**Raises**: `SerializationError` if serialization fails

##### deserialize

```python
def deserialize(data: bytes, format: SerializationFormat | None = None, target_type: type[T] | None = None) -> Any
```

Deserialize bytes to an object.

| Parameter | Type | Description |
| --- | --- | --- |
| `data` | `bytes` | Serialized data |
| `format` | `SerializationFormat \| None` | Format of `data` (default: `default_format`) |
| `target_type` | `type \| None` | Optional type to convert the result to |

**Returns**: `Any` - Deserialized data

**Raises**: `SerializationError` if deserialization fails

##### serialize_to_file

```python
def serialize_to_file(data: Any, path: str) -> bool
```

Serialize data and write to file.

##### deserialize_from_file

```python
def deserialize_from_file(path: str) -> Any
```

Read file and deserialize.

---

### SerializationManager

High-level serialization management with format detection.

```python
from codomyrmex.serialization import SerializationManager
```

#### Methods

##### deserialize

```python
def deserialize(data: str | bytes, format: str | None = None) -> Any
```

Omit `format` for JSON or YAML text. The manager tries JSON first and
uses the safe YAML loader on a JSON syntax error. Plain text may be a valid
YAML scalar. Malformed input rejected by both parsers raises
`SerializationError`. A binary pickle header does not establish trust.
Select `format="pickle"` explicitly only for data from a trusted source.

##### register_serializer

```python
def register_serializer(format: str, serializer: Serializer) -> None
```

Use the registered name with both `serialize` and `deserialize`. For
`"json"` and `"yaml"`, the manager always passes the matching text format
to the serializer. Other names use the registered default in both directions.
Treat any name configured for pickle as an explicit trusted-data choice.

---

## Exceptions

### SerializationError

```python
from codomyrmex.serialization import SerializationError
```

Raised when serialization operations fail. Inherits from `CodomyrmexError`.

---

## Usage Examples

### JSON Serialization

```python
from codomyrmex.serialization import Serializer

serializer = Serializer()  # JSON by default

data = {"name": "example", "values": [1, 2, 3]}
serialized = serializer.serialize(data)

restored = serializer.deserialize(serialized)
assert restored == data
```

### YAML Serialization

```python
from codomyrmex.serialization import SerializationFormat, Serializer

serializer = Serializer(SerializationFormat.YAML)

config = {
    "database": {"host": "localhost", "port": 5432},
    "debug": True
}

serializer.to_file(config, "config.yaml")
loaded = serializer.from_file("config.yaml")
```

### Auto-Detection

```python
from codomyrmex.serialization import SerializationManager

manager = SerializationManager()

payload = manager.serialize({"count": 3}, format="yaml")
assert manager.deserialize(payload) == {"count": 3}
```

---

## Supported Formats

| Format | Extension | Description |
| --- | --- | --- |
| JSON | `.json` | JavaScript Object Notation |
| YAML | `.yaml`, `.yml` | YAML Ain't Markup Language |
| TOML | `.toml` | Tom's Obvious Minimal Language |
| Pickle | `.pkl`, `.pickle` | Python object serialization |
| MessagePack | `.msgpack`, `.mp` | Binary JSON alternative |

---

## Integration

### Dependencies

- Python standard library (`json`, `pickle`)
- `pyyaml` - YAML support
- `toml` - TOML support (optional)
- `msgpack` - MessagePack support (optional)
- `codomyrmex.logging_monitoring` for logging
- `codomyrmex.exceptions` for error handling

### Related Modules

- [`config_management`](../config_management/API_SPECIFICATION.md) - Configuration files
- [`documents`](../documents/API_SPECIFICATION.md) - Document handling
- [`cache`](../cache/API_SPECIFICATION.md) - Cache serialization

---

## Navigation

- **Human Documentation**: [README.md](README.md)
- **Technical Documentation**: [AGENTS.md](AGENTS.md)
- **Functional Specification**: [SPEC.md](SPEC.md)
- **Parent**: [codomyrmex](../AGENTS.md)
