"""Exception reporting preserves structured data on the original exception."""

import json
import subprocess

import pytest

from codomyrmex.utils.cli_helpers import enhanced_error_context


@pytest.mark.parametrize(
    "error",
    [
        json.JSONDecodeError("invalid", "bad", 1),
        UnicodeDecodeError("utf-8", b"\xff", 0, 1, "invalid"),
        subprocess.CalledProcessError(1, "command", stderr=b"diagnostic"),
        ValueError("bad input"),
    ],
)
def test_context_preserves_exception_and_traceback(error):
    original_args = error.args
    with pytest.raises(type(error)) as caught, enhanced_error_context("parse"):
        raise error
    assert caught.value is error
    assert caught.value.args == original_args
    assert caught.value.__traceback__ is not None
    assert any(
        "Operation: parse" in note and "Correlation ID: op_" in note
        for note in error.__notes__
    )


def test_nested_context_preserves_existing_notes_in_order():
    error = ValueError("bad input")
    error.add_note("original note")
    with pytest.raises(ValueError) as caught:
        with enhanced_error_context("outer"), enhanced_error_context("inner"):
            raise error
    assert caught.value is error
    original, inner, outer = error.__notes__
    assert original == "original note"
    assert "Operation: inner" in inner
    assert "Operation: outer" in outer
