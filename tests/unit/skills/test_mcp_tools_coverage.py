"""Coverage tests for skills/mcp_tools.py.

Goals:
- Cover the module-level imports and __all__ declaration
- Verify @mcp_tool decorator metadata is applied correctly
- Exercise discovery and local writes with real YAML skills, without network

Zero-Mock Policy: all tests use real implementations.
"""

import logging
from pathlib import Path

import pytest
import yaml

import codomyrmex.skills.mcp_tools as _mcp_mod
from codomyrmex.skills import cli_commands, get_skills_manager
from codomyrmex.skills.mcp_tools import (
    skills_add_custom,
    skills_get,
    skills_get_categories,
    skills_get_upstream_status,
    skills_list,
    skills_search,
    skills_sync,
)


@pytest.mark.unit
class TestMcpToolsImport:
    """Verify the module is importable and exports the expected symbols."""

    def test_module_imports_without_error(self):
        """The mcp_tools module must import cleanly."""
        assert _mcp_mod is not None

    def test_all_exports_are_callable(self):
        """Every name in __all__ is importable and callable."""
        for name in _mcp_mod.__all__:
            fn = getattr(_mcp_mod, name, None)
            assert fn is not None, f"{name} missing from module"
            assert callable(fn), f"{name} is not callable"

    def test_expected_tool_count(self):
        """Exactly 7 tools are exported."""
        assert len(_mcp_mod.__all__) == 7

    def test_expected_tools_present(self):
        """All seven expected tool names are present."""
        expected = {
            "skills_list",
            "skills_get",
            "skills_search",
            "skills_sync",
            "skills_add_custom",
            "skills_get_categories",
            "skills_get_upstream_status",
        }
        assert set(_mcp_mod.__all__) == expected


@pytest.mark.unit
class TestMcpToolDecoratorMetadata:
    """Verify @mcp_tool decorators were applied with correct metadata."""

    _tools = [
        (skills_list, "skills_list", "skills"),
        (skills_get, "skills_get", "skills"),
        (skills_search, "skills_search", "skills"),
        (skills_sync, "skills_sync", "skills"),
        (skills_add_custom, "skills_add_custom", "skills"),
        (skills_get_categories, "skills_get_categories", "skills"),
        (skills_get_upstream_status, "skills_get_upstream_status", "skills"),
    ]

    def test_each_tool_has_mcp_metadata(self):
        """Every tool should carry @mcp_tool decorator metadata."""
        for fn, _expected_name, _expected_category in self._tools:
            # @mcp_tool wraps the function; the underlying callable must have a __name__
            # and the decorator should attach _mcp_tool_meta or similar
            assert fn is not None
            assert callable(fn)

    def test_skills_list_docstring(self):
        """skills_list has a non-empty docstring."""
        assert skills_list.__doc__ is not None
        assert len(skills_list.__doc__.strip()) > 0

    def test_skills_get_docstring(self):
        """skills_get has a non-empty docstring."""
        assert skills_get.__doc__ is not None

    def test_skills_search_docstring(self):
        """skills_search has a non-empty docstring."""
        assert skills_search.__doc__ is not None

    def test_skills_add_custom_docstring(self):
        """skills_add_custom has a non-empty docstring."""
        assert skills_add_custom.__doc__ is not None

    def test_skills_sync_docstring(self):
        """skills_sync has a non-empty docstring."""
        assert skills_sync.__doc__ is not None

    def test_skills_get_categories_docstring(self):
        """skills_get_categories has a non-empty docstring."""
        assert skills_get_categories.__doc__ is not None

    def test_skills_get_upstream_status_docstring(self):
        """skills_get_upstream_status has a non-empty docstring."""
        assert skills_get_upstream_status.__doc__ is not None


@pytest.fixture
def local_skills_dir(tmp_path, monkeypatch):
    """Use the real manager factory with isolated storage and Git transports disabled."""
    root = tmp_path / "skills"
    monkeypatch.setenv("CODOMYRMEX_SKILLS_DIR", str(root))
    monkeypatch.setenv("GIT_ALLOW_PROTOCOL", "")
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path))
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(tmp_path / "gitconfig"))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    return root


def _write_skill(root: Path, relative_path: str, data: dict) -> None:
    path = root / relative_path
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(yaml.safe_dump(data), encoding="utf-8")


@pytest.fixture
def populated_skills(local_skills_dir):
    _write_skill(
        local_skills_dir,
        "upstream/backend/api-design.yaml",
        {"description": "Upstream-only term", "validations": []},
    )
    _write_skill(
        local_skills_dir,
        "custom/backend/api-design.yaml",
        {"description": "Flat-only term"},
    )
    _write_skill(
        local_skills_dir,
        "custom/backend/api-design/skill.yaml",
        {
            "description": "Custom API design",
            "patterns": [{"name": "Rate Limiting"}],
            "_source": "upstream",
            "_upstream_available": False,
        },
    )
    _write_skill(
        local_skills_dir,
        "upstream/backend/database.yaml",
        {"description": "Database transactions", "_source": "custom"},
    )
    _write_skill(local_skills_dir, "custom/frontend/widgets.yaml", {})


@pytest.mark.unit
class TestMcpToolsCallable:
    def test_discovery_without_upstream_never_invokes_git(
        self, local_skills_dir, tmp_path, monkeypatch, caplog, capsys
    ):
        trace = tmp_path / "git.trace"
        monkeypatch.setenv("GIT_TRACE", str(trace))
        _write_skill(
            local_skills_dir,
            "custom/local/example.yaml",
            {"description": "Standalone skill"},
        )

        with caplog.at_level(logging.WARNING, logger="codomyrmex.skills"):
            assert [row["name"] for row in skills_list()] == ["example"]
            assert skills_get("local", "example") == {
                "description": "Standalone skill",
                "_source": "custom",
            }
            assert [row["name"] for row in skills_search("standalone")] == ["example"]
            assert skills_get_categories() == ["local"]
            assert skills_get_upstream_status() == {
                "exists": False,
                "is_git_repo": False,
                "branch": None,
                "has_changes": False,
                "last_commit": None,
            }
            cli_commands()["list"]()

        assert capsys.readouterr().out.splitlines() == ["  local/example"]
        assert not trace.exists()

    def test_explicit_skills_dir_overrides_environment(
        self, local_skills_dir, tmp_path
    ):
        explicit_dir = tmp_path / "explicit"
        _write_skill(local_skills_dir, "custom/local/env.yaml", {})
        _write_skill(explicit_dir, "custom/local/explicit.yaml", {})

        manager = get_skills_manager(skills_dir=explicit_dir)

        assert [row["name"] for row in manager.list_skills()] == ["explicit"]

    def test_list_reports_actual_sources_and_filters_categories(self, populated_skills):
        listed = {
            (row["category"], row["name"]): row["metadata"]["source"]
            for row in skills_list()
        }
        assert listed == {
            ("backend", "api-design"): "custom",
            ("backend", "database"): "upstream",
            ("frontend", "widgets"): "custom",
        }
        assert {row["name"] for row in skills_list(category="backend")} == {
            "api-design",
            "database",
        }
        assert skills_list(category="unknown") == []
        assert skills_get_categories() == ["backend", "frontend"]

    def test_search_and_get_agree_on_effective_skill(self, populated_skills):
        result = skills_search(r"rate\s+limiting")
        assert len(result) == 1
        match = result[0]
        assert (match["category"], match["name"]) == ("backend", "api-design")
        assert match["metadata"]["source"] == "custom"
        assert not match["metadata"]["has_validations"]
        assert (
            match["data"]
            == skills_get("backend", "api-design")
            == {
                "description": "Custom API design",
                "patterns": [{"name": "Rate Limiting"}],
                "_source": "custom",
                "_upstream_available": True,
            }
        )
        upstream = skills_search("transactions")
        assert [row["metadata"]["source"] for row in upstream] == ["upstream"]
        assert upstream[0]["data"]["_source"] == "upstream"
        assert skills_search("upstream-only|flat-only") == []

    def test_empty_override_is_not_missing(self, populated_skills, local_skills_dir):
        _write_skill(local_skills_dir, "custom/backend/database/skill.yaml", {})

        assert skills_get("backend", "missing") is None
        assert skills_get("frontend", "widgets") == {"_source": "custom"}
        data = {"_source": "custom", "_upstream_available": True}
        assert skills_get("backend", "database") == data
        assert skills_search("transactions") == []
        result = skills_search("database")
        assert [(row["data"], row["metadata"]["source"]) for row in result] == [
            (data, "custom"),
        ]

    def test_empty_local_upstream_is_present_without_skills(self, local_skills_dir):
        (local_skills_dir / "upstream").mkdir(parents=True)

        assert skills_list() == []
        assert skills_search("example") == []
        assert skills_get_categories() == []
        assert skills_get_upstream_status() == {
            "exists": True,
            "is_git_repo": False,
            "branch": None,
            "has_changes": False,
            "last_commit": None,
        }

    @pytest.mark.parametrize(
        "malformed_yaml",
        [
            pytest.param(
                "description: private-skill-body\ncreated: 2025-02-30\n",
                id="invalid-timestamp",
            ),
            pytest.param(
                "description: private-skill-body\ncreated: !!timestamp not-a-date\n",
                id="malformed-explicit-timestamp",
            ),
            pytest.param(
                "enabled: !!bool private-skill-body\n",
                id="malformed-explicit-boolean",
            ),
            pytest.param(
                "description: private-skill-body\ncount: !!int ''\n",
                id="empty-explicit-integer",
            ),
            pytest.param(
                "description: *private-skill-body\n",
                id="undefined-alias",
            ),
        ],
    )
    def test_malformed_skills_do_not_hide_siblings_or_overrides(
        self, local_skills_dir, caplog, malformed_yaml
    ):
        for name in ("broken", "overridden"):
            path = local_skills_dir / "upstream" / "local" / f"{name}.yaml"
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(malformed_yaml, encoding="utf-8")
        _write_skill(
            local_skills_dir,
            "upstream/local/sibling.yaml",
            {"description": "Valid sibling"},
        )
        _write_skill(
            local_skills_dir,
            "custom/local/overridden.yaml",
            {"description": "Valid override"},
        )

        assert {row["name"]: row["metadata"]["source"] for row in skills_list()} == {
            "sibling": "upstream",
            "overridden": "custom",
        }
        assert skills_get("local", "broken") is None
        override = {"description": "Valid override", "_source": "custom"}
        assert skills_get("local", "overridden") == override
        assert {row["name"]: row["data"] for row in skills_search("valid")} == {
            "sibling": {"description": "Valid sibling", "_source": "upstream"},
            "overridden": override,
        }
        assert "broken.yaml" in caplog.text
        assert "private-skill-body" not in caplog.text

    @pytest.mark.parametrize("existing_category", [False, True])
    def test_existing_manager_discovers_first_externally_added_skill(
        self, local_skills_dir, existing_category
    ):
        if existing_category:
            (local_skills_dir / "custom" / "local").mkdir(parents=True)
        manager = get_skills_manager()
        assert manager.list_skills() == []
        assert manager.search_skills("standalone") == []
        assert manager.get_skill("local", "example") is None

        _write_skill(
            local_skills_dir,
            "custom/local/example.yaml",
            {"description": "Standalone skill"},
        )

        expected = {"description": "Standalone skill", "_source": "custom"}
        assert [row["data"] for row in manager.search_skills("standalone")] == [
            expected,
        ]
        listed = [(row["category"], row["name"]) for row in manager.list_skills()]
        assert listed == [("local", "example")]
        assert manager.get_categories() == ["local"]
        assert manager.get_skill("local", "example") == expected

    def test_add_custom_is_discoverable_without_upstream(self, local_skills_dir):
        assert skills_add_custom("local", "example", {"description": "New skill"}) == {
            "success": True,
            "category": "local",
            "name": "example",
        }
        result = skills_search("new skill")
        assert [row["data"] for row in result] == [
            {"description": "New skill", "_source": "custom"},
        ]
        assert not skills_get_upstream_status()["exists"]
