"""Integration tests for Hermes Semantic Canvas Parsing."""

import json
from pathlib import Path

import pytest

from codomyrmex.agents.hermes.mcp_tools import hermes_parse_canvas


def test_hermes_parse_canvas_tool(tmp_path: Path) -> None:
    """Verify that the hermes_parse_canvas MCP tool correctly parses .canvas files."""
    vault_path = tmp_path / "canvas_vault"
    vault_path.mkdir(parents=True, exist_ok=True)

    canvas_file = vault_path / "architecture.canvas"

    # Create a real, valid Obsidian canvas JSON structure
    canvas_data = {
        "nodes": [
            {
                "id": "node1",
                "type": "text",
                "text": "Core Gateway",
                "x": 0,
                "y": 0,
                "width": 200,
                "height": 100,
            },
            {
                "id": "node2",
                "type": "file",
                "file": "Sessions/TestSession.md",
                "x": 300,
                "y": 0,
                "width": 200,
                "height": 100,
            },
        ],
        "edges": [
            {
                "id": "edge1",
                "fromNode": "node1",
                "fromSide": "right",
                "toNode": "node2",
                "toSide": "left",
                "label": "syncs to",
            }
        ],
    }

    canvas_file.write_text(json.dumps(canvas_data))

    # Execute the MCP tool
    result = hermes_parse_canvas(str(vault_path), "architecture.canvas")

    assert result["status"] == "success"

    nodes = result["nodes"]
    edges = result["edges"]

    assert len(nodes) == 2
    assert nodes[0]["id"] == "node1"
    assert nodes[0]["type"] == "text"
    assert nodes[0]["content"] == "Core Gateway"

    assert nodes[1]["id"] == "node2"
    assert nodes[1]["type"] == "file"
    assert nodes[1]["file"] == "Sessions/TestSession.md"

    assert len(edges) == 1
    assert edges[0]["fromNode"] == "node1"
    assert edges[0]["toNode"] == "node2"
    assert edges[0]["label"] == "syncs to"


def test_hermes_parse_canvas_missing_file(tmp_path: Path) -> None:
    """Verify hermes_parse_canvas handles missing files gracefully."""
    vault_path = tmp_path / "canvas_vault_missing"
    vault_path.mkdir(parents=True, exist_ok=True)

    result = hermes_parse_canvas(str(vault_path), "doesntexist.canvas")
    assert result["status"] == "error"
    assert "Canvas not found" in result["message"]


# ── Vault containment (GHSA-5jxj-mv8w-6hxp) ──────────────────────────

_OUTSIDE_CANVAS = {
    "nodes": [
        {
            "id": "leak",
            "type": "text",
            "text": "SECRET OUTSIDE THE VAULT",
            "x": 0,
            "y": 0,
            "width": 10,
            "height": 10,
        }
    ],
    "edges": [],
}


def _vault_and_outside(tmp_path: Path) -> tuple[Path, Path]:
    vault_path = tmp_path / "canvas_vault"
    vault_path.mkdir()
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "secret.canvas").write_text(json.dumps(_OUTSIDE_CANVAS))
    return vault_path, outside


def _assert_refused(result: dict) -> None:
    assert result["status"] == "error"
    assert "traversal" in result["message"]
    assert "nodes" not in result
    assert "SECRET" not in json.dumps(result)


def test_hermes_parse_canvas_rejects_absolute_name(tmp_path: Path) -> None:
    vault_path, outside = _vault_and_outside(tmp_path)
    _assert_refused(hermes_parse_canvas(str(vault_path), str(outside / "secret")))
    _assert_refused(
        hermes_parse_canvas(str(vault_path), str(outside / "secret.canvas"))
    )


def test_hermes_parse_canvas_rejects_dotdot(tmp_path: Path) -> None:
    vault_path, _ = _vault_and_outside(tmp_path)
    _assert_refused(hermes_parse_canvas(str(vault_path), "../outside/secret"))


def test_hermes_parse_canvas_rejects_symlink_escape(tmp_path: Path) -> None:
    vault_path, outside = _vault_and_outside(tmp_path)
    try:
        (vault_path / "boards").symlink_to(outside)
    except (OSError, NotImplementedError) as exc:
        pytest.skip(f"symlinks unavailable: {exc}")
    _assert_refused(hermes_parse_canvas(str(vault_path), "boards/secret"))


def test_hermes_parse_canvas_nested_name_inside_vault(tmp_path: Path) -> None:
    vault_path, _ = _vault_and_outside(tmp_path)
    (vault_path / "boards").mkdir()
    (vault_path / "boards" / "plan.canvas").write_text(json.dumps(_OUTSIDE_CANVAS))
    result = hermes_parse_canvas(str(vault_path), "boards/plan")
    assert result["status"] == "success"
    assert result["nodes"][0]["id"] == "leak"
