"""Regression tests for the Google batch processor response parser."""

from __future__ import annotations

import importlib.util

import pytest
from tests.support.repo_paths import REPO_ROOT

SCRIPT_PATH = REPO_ROOT / "scripts" / "agents" / "google" / "google_batch_processor.py"


def _load_module():
    spec = importlib.util.spec_from_file_location("google_batch_processor", SCRIPT_PATH)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.unit
def test_parse_response_parses_json_object() -> None:
    module = _load_module()
    assert module._parse_response('{"summary": "ok", "count": 2}') == {
        "summary": "ok",
        "count": 2,
    }


@pytest.mark.unit
def test_parse_response_keeps_malformed_object_as_raw_string() -> None:
    module = _load_module()
    raw = "{not valid json"
    assert module._parse_response(raw) == raw


@pytest.mark.unit
def test_parse_response_keeps_non_object_string() -> None:
    module = _load_module()
    assert module._parse_response("plain text") == "plain text"


@pytest.mark.unit
def test_parse_response_does_not_evaluate_code(tmp_path) -> None:
    module = _load_module()
    sentinel = tmp_path / "pwned"
    payload = (
        '{__import__("pathlib").Path(' + repr(str(sentinel)) + ').write_text("x")}'
    )
    result = module._parse_response(payload)
    assert result == payload
    assert not sentinel.exists()


@pytest.mark.unit
def test_source_contains_no_eval_call() -> None:
    assert "eval(" not in SCRIPT_PATH.read_text(encoding="utf-8")
