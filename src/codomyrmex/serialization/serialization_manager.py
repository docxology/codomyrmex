"""Serialization manager — registry and orchestrator for multiple formats.

Manages named serializers, auto-detection by format, schema validation,
batch serialization, and serialization statistics.
"""

from __future__ import annotations

import json
import time
from dataclasses import dataclass
from typing import Any

from codomyrmex.logging_monitoring import get_logger

from .exceptions import SerializationError
from .serializer import SerializationFormat, Serializer

logger = get_logger(__name__)

_TEXT_FORMATS = {"json": SerializationFormat.JSON, "yaml": SerializationFormat.YAML}


@dataclass
class SerializationResult:
    """Result of a serialization operation."""

    format: str
    input_type: str
    output_size: int
    duration_seconds: float
    success: bool
    error: str = ""


class SerializationManager:
    """Manager for serialization operations with statistics and format detection.

    Example::

        mgr = SerializationManager()
        data = {"name": "test", "value": 42}
        serialized = mgr.serialize(data, format="json")
        deserialized = mgr.deserialize(serialized, format="json")
        assert deserialized == data
    """

    def __init__(self) -> None:
        """Initialize the SerializationManager."""
        self._serializers: dict[str, Serializer] = {}
        self._stats: list[SerializationResult] = []

    def get_serializer(self, format: str = "json") -> Serializer:
        """Get or create a serializer for a format.

        Args:
            format: A built-in format (``json``, ``yaml``, ``pickle``) or a name
                registered with :meth:`register_serializer`.

        Returns:
            Serializer instance.

        Raises:
            ValueError: If the format is neither built in nor registered.
                (It used to fall back to JSON silently, so e.g. ``"toml"``
                produced JSON and was then listed as supported.)

        """
        if format not in self._serializers:
            try:
                fmt = SerializationFormat(format)
            except ValueError:
                known = sorted(
                    {f.value for f in SerializationFormat} | set(self._serializers)
                )
                raise ValueError(
                    f"Unsupported serialization format {format!r}; "
                    f"use one of {known} or register_serializer()"
                ) from None
            self._serializers[format] = Serializer(default_format=fmt)
        return self._serializers[format]

    def register_serializer(self, format: str, serializer: Serializer) -> None:
        """Register a custom serializer for a format."""
        self._serializers[format] = serializer
        logger.info("Registered custom serializer for format: %s", format)

    def supported_formats(self) -> list[str]:
        """list all registered/available formats."""
        return sorted(self._serializers.keys())

    # ── Serialize / Deserialize ─────────────────────────────────────

    def serialize(self, obj: Any, format: str = "json") -> str | bytes:
        """Serialize an object with timing and error tracking.

        Args:
            obj: Object to serialize.
            format: Target format.

        Returns:
            Serialized data.

        """
        start = time.time()
        try:
            serializer = self.get_serializer(format)
            if format in _TEXT_FORMATS:
                result = serializer.serialize(obj, _TEXT_FORMATS[format])
            else:
                result = serializer.serialize(obj)
            self._stats.append(
                SerializationResult(
                    format=format,
                    input_type=type(obj).__name__,
                    output_size=len(result) if isinstance(result, (str, bytes)) else 0,
                    duration_seconds=time.time() - start,
                    success=True,
                )
            )
            return result
        except Exception as e:
            self._stats.append(
                SerializationResult(
                    format=format,
                    input_type=type(obj).__name__,
                    output_size=0,
                    duration_seconds=time.time() - start,
                    success=False,
                    error=str(e),
                )
            )
            raise

    def deserialize(self, data: str | bytes, format: str | None = None) -> Any:
        """Deserialize a named format or detect JSON and safe YAML.

        Only select pickle explicitly, and only for trusted data. JSON and YAML
        select text codecs even when a registered serializer defaults to pickle.
        Other registered names use the serializer's default in both directions.
        """
        data_bytes = data.encode("utf-8") if isinstance(data, str) else data
        if format is not None:
            serializer = self.get_serializer(format)
            if format in _TEXT_FORMATS:
                return serializer.deserialize(data_bytes, _TEXT_FORMATS[format])
            return serializer.deserialize(data_bytes)
        if data_bytes.startswith(b"\x80"):
            raise SerializationError(
                "Detected binary pickle. Specify format='pickle' only for trusted data."
            )

        # Only a JSON syntax error warrants a second attempt with safe YAML.
        try:
            return self.get_serializer("json").deserialize(
                data_bytes, SerializationFormat.JSON
            )
        except SerializationError as exc:
            if not isinstance(exc.__cause__, json.JSONDecodeError):
                raise
        return self.get_serializer("yaml").deserialize(
            data_bytes, SerializationFormat.YAML
        )

    def serialize_batch(
        self, objects: list[Any], format: str = "json"
    ) -> list[str | bytes]:
        """Serialize multiple objects in sequence.

        Args:
            objects: list of objects to serialize.
            format: Target format.

        Returns:
            list of serialized outputs.

        """
        return [self.serialize(obj, format=format) for obj in objects]

    def round_trip(self, obj: Any, format: str = "json") -> Any:
        """Serialize then deserialize — useful for testing consistency.

        Returns:
            The deserialized object after a round trip.

        """
        serialized = self.serialize(obj, format=format)
        return self.deserialize(serialized, format=format)

    # ── Statistics ──────────────────────────────────────────────────

    @property
    def operation_count(self) -> int:
        """Get the total number of serialization operations performed."""
        return len(self._stats)

    @property
    def error_count(self) -> int:
        """Get the total number of serialization errors encountered."""
        return sum(1 for s in self._stats if not s.success)

    def summary(self) -> dict[str, Any]:
        """Return serialization statistics summary."""
        if not self._stats:
            return {"operations": 0, "errors": 0}
        successful = [s for s in self._stats if s.success]
        return {
            "operations": len(self._stats),
            "errors": self.error_count,
            "formats_used": list({s.format for s in self._stats}),
            "total_bytes": sum(s.output_size for s in successful),
            "avg_duration_ms": (
                sum(s.duration_seconds for s in successful) / max(len(successful), 1)
            )
            * 1000,
        }

    def clear_stats(self) -> None:
        """Reset operation statistics."""
        self._stats.clear()
