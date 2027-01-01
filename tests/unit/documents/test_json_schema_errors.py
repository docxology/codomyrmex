"""Keep schema violations distinct from JSON syntax and file errors."""

import pytest

from codomyrmex.documents.exceptions import DocumentReadError, DocumentValidationError
from codomyrmex.documents.formats.json_handler import read_json


def test_json_schema_error_retains_details(tmp_path):
    path = tmp_path / "record.json"
    path.write_text('{"name": 42}', encoding="utf-8")
    with pytest.raises(DocumentValidationError) as exc:
        read_json(
            path, encoding="utf-8", schema={"properties": {"name": {"type": "string"}}}
        )
    assert "42" in exc.value.context["validation_errors"][0]

    path.write_text("{", encoding="utf-8")
    with pytest.raises(DocumentReadError, match="Invalid JSON"):
        read_json(path, encoding="utf-8", schema={"type": "object"})
