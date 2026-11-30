"""Tests for Obsidian note CRUD operations."""

from pathlib import Path

import pytest

from codomyrmex.agentic_memory.obsidian.crud import (
    append_note,
    create_note,
    delete_note,
    get_frontmatter,
    move_note,
    prepend_note,
    read_note,
    read_note_raw,
    remove_frontmatter_key,
    rename_note,
    set_frontmatter,
    update_note,
)
from codomyrmex.agentic_memory.obsidian.vault import ObsidianVault


class TestCreateNote:
    """Test suite for CreateNote."""

    def test_create_basic(self, tmp_vault):
        vault = ObsidianVault(tmp_vault)
        note = create_note(vault, "New Note.md", content="Hello world")
        assert note.title == "New Note"
        assert note.content == "Hello world"
        assert (tmp_vault / "New Note.md").exists()

    def test_create_with_frontmatter(self, tmp_vault):
        vault = ObsidianVault(tmp_vault)
        fm = {"title": "Created", "tags": ["auto"]}
        note = create_note(vault, "Created.md", content="Body", frontmatter=fm)
        assert note.frontmatter["title"] == "Created"

    def test_create_in_subfolder(self, tmp_vault):
        vault = ObsidianVault(tmp_vault)
        create_note(vault, "deep/folder/Note.md", content="Deep")
        assert (tmp_vault / "deep" / "folder" / "Note.md").exists()

    def test_create_adds_md_extension(self, tmp_vault):
        vault = ObsidianVault(tmp_vault)
        create_note(vault, "NoExt", content="Test")
        assert (tmp_vault / "NoExt.md").exists()

    def test_create_duplicate_raises(self, tmp_vault):
        vault = ObsidianVault(tmp_vault)
        with pytest.raises(FileExistsError):
            create_note(vault, "My Test Note.md")

    def test_create_traversal_blocked(self, tmp_vault):
        vault = ObsidianVault(tmp_vault)
        with pytest.raises(ValueError, match="traversal"):
            create_note(vault, "../../etc/passwd")


class TestReadNote:
    """Test suite for ReadNote."""

    def test_read_existing(self, tmp_vault):
        vault = ObsidianVault(tmp_vault)
        note = read_note(vault, "My Test Note.md")
        assert note.frontmatter["title"] == "My Test Note"
        assert len(note.links) > 0

    def test_read_not_found(self, tmp_vault):
        vault = ObsidianVault(tmp_vault)
        with pytest.raises(FileNotFoundError):
            read_note(vault, "Nonexistent.md")

    def test_read_without_extension(self, tmp_vault):
        vault = ObsidianVault(tmp_vault)
        note = read_note(vault, "Simple Note")
        assert note.title == "Simple Note"


class TestUpdateNote:
    """Test suite for UpdateNote."""

    def test_update_content(self, tmp_vault):
        vault = ObsidianVault(tmp_vault)
        update_note(vault, "Simple Note.md", content="Updated content")
        # Re-read to verify
        note2 = read_note(vault, "Simple Note.md")
        assert "Updated content" in note2.content

    def test_update_frontmatter(self, tmp_vault):
        vault = ObsidianVault(tmp_vault)
        update_note(vault, "My Test Note.md", frontmatter={"new_key": "new_value"})
        note2 = read_note(vault, "My Test Note.md")
        assert note2.frontmatter["new_key"] == "new_value"
        # Original keys preserved
        assert note2.frontmatter["title"] == "My Test Note"

    def test_update_not_found(self, tmp_vault):
        vault = ObsidianVault(tmp_vault)
        with pytest.raises(FileNotFoundError):
            update_note(vault, "Nonexistent.md", content="x")


class TestDeleteNote:
    """Test suite for DeleteNote."""

    def test_delete_existing(self, tmp_vault):
        vault = ObsidianVault(tmp_vault)
        assert delete_note(vault, "Simple Note.md") is True
        assert not (tmp_vault / "Simple Note.md").exists()

    def test_delete_not_found(self, tmp_vault):
        vault = ObsidianVault(tmp_vault)
        assert delete_note(vault, "Nonexistent.md") is False

    def test_delete_traversal_blocked(self, tmp_vault):
        vault = ObsidianVault(tmp_vault)
        with pytest.raises(ValueError, match="traversal"):
            delete_note(vault, "../../etc/passwd")


class TestFrontmatter:
    """Test suite for Frontmatter."""

    def test_get_frontmatter(self, tmp_vault):
        vault = ObsidianVault(tmp_vault)
        fm = get_frontmatter(vault, "My Test Note.md")
        assert fm["title"] == "My Test Note"
        assert "testing" in fm["tags"]

    def test_set_frontmatter_merge(self, tmp_vault):
        vault = ObsidianVault(tmp_vault)
        set_frontmatter(vault, "My Test Note.md", {"priority": "high"})
        fm = get_frontmatter(vault, "My Test Note.md")
        assert fm["priority"] == "high"
        assert fm["title"] == "My Test Note"  # Original preserved


class TestRenameNote:
    """Test suite for RenameNote."""

    def test_rename_basic(self, tmp_vault):
        vault = ObsidianVault(tmp_vault)
        note = rename_note(vault, "Simple Note.md", "Renamed Note.md")
        assert note.title == "Renamed Note"
        assert not (tmp_vault / "Simple Note.md").exists()
        assert (tmp_vault / "Renamed Note.md").exists()

    def test_rename_updates_links(self, tmp_vault):
        vault = ObsidianVault(tmp_vault)
        # Simple Note links to My Test Note. Rename My Test Note.
        rename_note(vault, "My Test Note.md", "Renamed Test.md")
        # Check that Simple Note's content was updated
        content = (tmp_vault / "Simple Note.md").read_text()
        assert "[[Renamed Test]]" in content

    def test_rename_not_found(self, tmp_vault):
        vault = ObsidianVault(tmp_vault)
        with pytest.raises(FileNotFoundError):
            rename_note(vault, "Nonexistent.md", "New.md")

    def test_rename_target_exists(self, tmp_vault):
        vault = ObsidianVault(tmp_vault)
        with pytest.raises(FileExistsError):
            rename_note(vault, "Simple Note.md", "My Test Note.md")


# ── Vault containment (GHSA-5jxj-mv8w-6hxp) ──────────────────────────
#
# Every CRUD entry point must keep reads and writes inside the vault.
# These tests use real files and real symlinks next to the vault and
# assert on the outside files themselves, not only on the exception.

SECRET = "---\ntitle: outside\n---\nSECRET OUTSIDE THE VAULT\n"


@pytest.fixture
def outside(tmp_path):
    """A directory beside the vault holding a file that must stay untouched."""
    out = tmp_path / "outside"
    out.mkdir()
    (out / "secret.md").write_text(SECRET)
    return out


def _symlink_or_skip(link: Path, target: Path) -> None:
    """Create a real symlink, skipping where the OS refuses (e.g. Windows)."""
    try:
        link.symlink_to(target)
    except (OSError, NotImplementedError) as exc:
        pytest.skip(f"symlinks unavailable: {exc}")


class TestVaultContainment:
    """Absolute names, ``..`` components and symlinks cannot leave the vault."""

    def test_absolute_create_does_not_write_outside(self, tmp_vault, outside):
        vault = ObsidianVault(tmp_vault)
        target = outside / "planted.md"
        with pytest.raises(ValueError, match="traversal"):
            create_note(vault, str(target), content="pwned")
        assert not target.exists()

    def test_absolute_create_without_suffix(self, tmp_vault, outside):
        vault = ObsidianVault(tmp_vault)
        with pytest.raises(ValueError, match="traversal"):
            create_note(vault, str(outside / "planted"), content="pwned")
        assert not (outside / "planted.md").exists()

    def test_absolute_overwrite_leaves_outside_file(self, tmp_vault, outside):
        vault = ObsidianVault(tmp_vault)
        with pytest.raises(ValueError, match="traversal"):
            create_note(
                vault, str(outside / "secret.md"), content="pwned", overwrite=True
            )
        assert (outside / "secret.md").read_text() == SECRET

    @pytest.mark.parametrize(
        "operation",
        [read_note, read_note_raw, get_frontmatter],
        ids=["read_note", "read_note_raw", "get_frontmatter"],
    )
    def test_absolute_read_rejected(self, tmp_vault, outside, operation):
        vault = ObsidianVault(tmp_vault)
        with pytest.raises(ValueError, match="traversal"):
            operation(vault, str(outside / "secret.md"))

    @pytest.mark.parametrize(
        "operation",
        [
            lambda v, n: update_note(v, n, content="pwned"),
            lambda v, n: append_note(v, n, "pwned"),
            lambda v, n: prepend_note(v, n, "pwned"),
            lambda v, n: set_frontmatter(v, n, {"pwned": True}),
            lambda v, n: remove_frontmatter_key(v, n, "title"),
        ],
        ids=["update", "append", "prepend", "set_frontmatter", "remove_key"],
    )
    def test_absolute_modify_leaves_outside_file(self, tmp_vault, outside, operation):
        vault = ObsidianVault(tmp_vault)
        with pytest.raises(ValueError, match="traversal"):
            operation(vault, str(outside / "secret.md"))
        assert (outside / "secret.md").read_text() == SECRET

    def test_absolute_delete_leaves_outside_file(self, tmp_vault, outside):
        vault = ObsidianVault(tmp_vault)
        with pytest.raises(ValueError, match="traversal"):
            delete_note(vault, str(outside / "secret.md"))
        assert (outside / "secret.md").read_text() == SECRET

    def test_absolute_template_is_not_read(self, tmp_vault, outside):
        vault = ObsidianVault(tmp_vault)
        with pytest.raises(ValueError, match="traversal"):
            create_note(vault, "From Template.md", template=str(outside / "secret"))
        assert not (tmp_vault / "From Template.md").exists()

    def test_rename_cannot_pull_outside_file_in(self, tmp_vault, outside):
        vault = ObsidianVault(tmp_vault)
        with pytest.raises(ValueError, match="traversal"):
            rename_note(vault, str(outside / "secret.md"), "Stolen.md")
        assert (outside / "secret.md").read_text() == SECRET
        assert not (tmp_vault / "Stolen.md").exists()

    def test_rename_cannot_push_note_outside(self, tmp_vault, outside):
        vault = ObsidianVault(tmp_vault)
        with pytest.raises(ValueError, match="traversal"):
            rename_note(vault, "Simple Note.md", str(outside / "moved.md"))
        assert (tmp_vault / "Simple Note.md").exists()
        assert not (outside / "moved.md").exists()

    def test_move_cannot_push_note_outside(self, tmp_vault, outside):
        vault = ObsidianVault(tmp_vault)
        with pytest.raises(ValueError, match="traversal"):
            move_note(vault, "Simple Note.md", to=str(outside) + "/")
        assert (tmp_vault / "Simple Note.md").exists()
        assert not (outside / "Simple Note.md").exists()

    def test_move_cannot_pull_outside_file_in(self, tmp_vault, outside):
        vault = ObsidianVault(tmp_vault)
        with pytest.raises(ValueError, match="traversal"):
            move_note(vault, str(outside / "secret.md"), to="inbox/")
        assert (outside / "secret.md").read_text() == SECRET

    @pytest.mark.parametrize(
        "name",
        [
            "../outside/secret",
            "sub/../../outside/secret",
            "./../outside/secret.md",
            "..\\outside\\secret",
        ],
    )
    def test_dotdot_components_rejected(self, tmp_vault, outside, name):
        vault = ObsidianVault(tmp_vault)
        with pytest.raises(ValueError, match="traversal"):
            update_note(vault, name, content="pwned")
        assert (outside / "secret.md").read_text() == SECRET

    @pytest.mark.parametrize(
        "name",
        ["C:/Windows/x", "C:x", "\\\\server\\share\\x", "\\rooted\\x"],
    )
    def test_windows_anchored_names_rejected_on_every_platform(self, tmp_vault, name):
        # Deliberate: drive letters, UNC shares and rooted backslash names are
        # refused everywhere, so a vault shared with Windows cannot escape.
        # Obsidian itself forbids ':' and '\\' in note names.
        vault = ObsidianVault(tmp_vault)
        with pytest.raises(ValueError, match="traversal"):
            create_note(vault, name, content="x")

    def test_symlinked_directory_escape_rejected(self, tmp_vault, outside):
        _symlink_or_skip(tmp_vault / "portal", outside)
        vault = ObsidianVault(tmp_vault)
        with pytest.raises(ValueError, match="traversal"):
            create_note(vault, "portal/planted.md", content="pwned")
        assert not (outside / "planted.md").exists()
        with pytest.raises(ValueError, match="traversal"):
            read_note(vault, "portal/secret")
        with pytest.raises(ValueError, match="traversal"):
            delete_note(vault, "portal/secret")
        assert (outside / "secret.md").read_text() == SECRET

    def test_symlinked_note_escape_rejected(self, tmp_vault, outside):
        _symlink_or_skip(tmp_vault / "innocent.md", outside / "secret.md")
        vault = ObsidianVault(tmp_vault)
        with pytest.raises(ValueError, match="traversal"):
            read_note_raw(vault, "innocent")
        with pytest.raises(ValueError, match="traversal"):
            append_note(vault, "innocent", "pwned")
        assert (outside / "secret.md").read_text() == SECRET

    def test_dangling_symlink_escape_rejected(self, tmp_vault, outside):
        target = outside / "not-yet.md"
        _symlink_or_skip(tmp_vault / "dangling.md", target)
        vault = ObsidianVault(tmp_vault)
        with pytest.raises(ValueError, match="traversal"):
            create_note(vault, "dangling.md", content="pwned", overwrite=True)
        assert not target.exists()

    def test_symlink_within_vault_still_works(self, tmp_vault):
        _symlink_or_skip(tmp_vault / "alias.md", tmp_vault / "Simple Note.md")
        vault = ObsidianVault(tmp_vault)
        assert read_note_raw(vault, "alias") == read_note_raw(vault, "Simple Note")

    def test_vault_root_reached_through_symlink(self, tmp_vault, tmp_path):
        link = tmp_path / "vault-link"
        _symlink_or_skip(link, tmp_vault)
        vault = ObsidianVault(link)
        note = create_note(vault, "Via Link/Note.md", content="ok")
        assert note.content == "ok"
        assert (tmp_vault / "Via Link" / "Note.md").read_text() == "ok"

    def test_resolve_vault_path_keeps_unresolved_root(self, tmp_vault, tmp_path):
        # The helper validates the resolved path but returns the plain join,
        # so callers that compare against ``vault.path`` children still match.
        from codomyrmex.agentic_memory.obsidian.crud import resolve_vault_path

        link = tmp_path / "vault-link"
        _symlink_or_skip(link, tmp_vault)
        resolved = resolve_vault_path(link, "Simple Note.md")
        assert resolved == link / "Simple Note.md"
        assert resolved.exists()

    @pytest.mark.parametrize(
        ("name", "relative"),
        [
            ("deep/folder/Note", "deep/folder/Note.md"),
            ("Spaces and Ünïcode", "Spaces and Ünïcode.md"),
            ("v1..2 release notes", "v1..2 release notes.md"),
            ("notes.v2.md", "notes.v2.md"),
            ("./inbox/Item", "inbox/Item.md"),
        ],
    )
    def test_normal_names_stay_in_vault(self, tmp_vault, name, relative):
        vault = ObsidianVault(tmp_vault)
        create_note(vault, name, content="body")
        assert (tmp_vault / relative).read_text() == "body"
        assert read_note_raw(vault, name) == "body"
        assert delete_note(vault, name) is True
        assert not (tmp_vault / relative).exists()

    def test_empty_name_rejected(self, tmp_vault):
        vault = ObsidianVault(tmp_vault)
        with pytest.raises(ValueError):
            create_note(vault, "", content="x")


class TestLinkRewriteContainment:
    """Wikilink rewrites after rename/move never write through symlinks."""

    LINKING = "Points at [[Simple Note]] from outside.\n"

    @pytest.fixture
    def linked_outside(self, tmp_vault, outside):
        target = outside / "linking.md"
        target.write_text(self.LINKING)
        _symlink_or_skip(tmp_vault / "innocent.md", target)
        return target

    def test_rename_does_not_rewrite_outside_file(self, tmp_vault, linked_outside):
        vault = ObsidianVault(tmp_vault)
        rename_note(vault, "Simple Note.md", "Renamed Note.md")
        assert linked_outside.read_text() == self.LINKING
        assert (tmp_vault / "Renamed Note.md").exists()

    def test_move_does_not_rewrite_outside_file(self, tmp_vault, linked_outside):
        vault = ObsidianVault(tmp_vault)
        move_note(vault, "Simple Note.md", to="archive/Moved Note.md")
        assert linked_outside.read_text() == self.LINKING
        assert (tmp_vault / "archive" / "Moved Note.md").exists()

    def test_links_inside_vault_still_rewritten(self, tmp_vault, linked_outside):
        vault = ObsidianVault(tmp_vault)
        (tmp_vault / "Linker.md").write_text("See [[Simple Note]].\n")
        rename_note(vault, "Simple Note.md", "Renamed Note.md")
        assert (tmp_vault / "Linker.md").read_text() == "See [[Renamed Note]].\n"
