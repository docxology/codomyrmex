"""Tests for Obsidian vault management."""

import pytest

from codomyrmex.agentic_memory.obsidian.vault import ObsidianVault


class TestObsidianVault:
    """Test suite for ObsidianVault."""

    def test_load_vault(self, tmp_vault):
        vault = ObsidianVault(tmp_vault)
        assert vault.path == tmp_vault.resolve()
        assert len(vault.notes) == 7  # 4 root + 1 nested + 1 daily + 1 template

    def test_vault_not_found(self, tmp_path):
        with pytest.raises(FileNotFoundError):
            ObsidianVault(tmp_path / "nonexistent")

    def test_vault_not_directory(self, tmp_path):
        f = tmp_path / "file.txt"
        f.write_text("not a dir")
        with pytest.raises(ValueError):
            ObsidianVault(f)

    def test_get_note_by_path(self, tmp_vault):
        vault = ObsidianVault(tmp_vault)
        note = vault.get_note("My Test Note.md")
        assert hasattr(note, "title")
        assert note.title == "My Test Note"

    def test_get_note_by_title(self, tmp_vault):
        vault = ObsidianVault(tmp_vault)
        note = vault.get_note("Simple Note")
        assert hasattr(note, "title")
        assert note.title == "Simple Note"

    def test_get_note_without_extension(self, tmp_vault):
        vault = ObsidianVault(tmp_vault)
        note = vault.get_note("My Test Note")
        assert note.title == "My Test Note"

    def test_get_note_not_found(self, tmp_vault):
        vault = ObsidianVault(tmp_vault)
        assert vault.get_note("Nonexistent") is None

    def test_metadata(self, tmp_vault):
        vault = ObsidianVault(tmp_vault)
        meta = vault.metadata
        assert meta.note_count == 7
        assert meta.tag_count > 0
        assert meta.link_count > 0

    def test_refresh(self, tmp_vault):
        vault = ObsidianVault(tmp_vault)
        _ = vault.notes  # Load cache
        (tmp_vault / "New Note.md").write_text("# New\nContent.")
        vault.refresh()
        assert len(vault.notes) == 8

    def test_excludes_dotfiles(self, tmp_vault):
        vault = ObsidianVault(tmp_vault)
        # .obsidian/ files should not be in notes
        for path in vault.notes:
            assert ".obsidian" not in path

    def test_get_config(self, tmp_vault):
        vault = ObsidianVault(tmp_vault)
        config = vault.get_config()
        assert "app" in config
        assert config["app"]["vimMode"] is False

    def test_get_all_tags(self, tmp_vault):
        vault = ObsidianVault(tmp_vault)
        tags = vault.get_all_tags()
        assert len(tags) > 0
        # Should have frontmatter tags from sample note
        assert "testing" in tags or "obsidian" in tags

    def test_nested_note_found(self, tmp_vault):
        vault = ObsidianVault(tmp_vault)
        # The nested note should be accessible
        found = False
        for path, note in vault.notes.items():
            if note.title == "Nested Note":
                found = True
                assert "subfolder" in path
        assert found


class TestScanContainment:
    """The vault scan ignores notes that are symlinks to files outside it."""

    SECRET = "SECRET OUTSIDE THE VAULT"

    @pytest.fixture
    def outside_note(self, tmp_path):
        out = tmp_path / "outside"
        out.mkdir()
        target = out / "secret.md"
        target.write_text(f"# Secret\n\n{self.SECRET}\n")
        return target

    @staticmethod
    def _symlink_or_skip(link, target):
        try:
            link.symlink_to(target)
        except (OSError, NotImplementedError) as exc:
            pytest.skip(f"symlinks unavailable: {exc}")

    def test_outside_symlinked_note_not_scanned(self, tmp_vault, outside_note):
        self._symlink_or_skip(tmp_vault / "innocent.md", outside_note)
        vault = ObsidianVault(tmp_vault)
        assert "innocent.md" not in vault.notes
        assert len(vault.notes) == 7
        assert all(self.SECRET not in n.content for n in vault.notes.values())

    def test_inside_symlinked_note_still_scanned(self, tmp_vault):
        self._symlink_or_skip(tmp_vault / "alias.md", tmp_vault / "Simple Note.md")
        vault = ObsidianVault(tmp_vault)
        assert "alias.md" in vault.notes
        assert len(vault.notes) == 8

    def test_search_tool_does_not_return_outside_content(self, tmp_vault, outside_note):
        from codomyrmex.agents.hermes.mcp_tools import hermes_search_vault

        self._symlink_or_skip(tmp_vault / "innocent.md", outside_note)
        result = hermes_search_vault(str(tmp_vault), "SECRET")
        assert result["status"] == "success"
        assert self.SECRET not in str(result)

    def test_symlink_loop_does_not_break_vault_load(self, tmp_vault):
        self._symlink_or_skip(tmp_vault / "loop.md", tmp_vault / "loop.md")
        vault = ObsidianVault(tmp_vault)
        assert "loop.md" not in vault.notes
        assert len(vault.notes) == 7
