"""A rendered PDF page is readable only for the duration of extraction."""

import pytest

from codomyrmex.vision.pdf_extractor import _rendered_page


def test_rendered_page_is_removed_after_use_or_error():
    pymupdf = pytest.importorskip("pymupdf")
    with pymupdf.open() as document:
        page = document.new_page(width=72, height=72)
        page.insert_text((8, 20), "Page")
        with _rendered_page(page) as image:
            assert image.read_bytes().startswith(b"\x89PNG")
            assert pymupdf.Pixmap(str(image)).width == 150
        assert not image.exists()

        interrupted = None
        with pytest.raises(RuntimeError, match="interrupted"):
            with _rendered_page(page) as interrupted:
                assert interrupted.is_file()
                raise RuntimeError("interrupted")
        assert interrupted is not None
        assert not interrupted.exists()


def test_page_images_are_released_individually_when_a_later_read_fails():
    pymupdf = pytest.importorskip("pymupdf")
    images = []
    with pymupdf.open() as document:
        for width in (72, 144, 216):
            document.new_page(width=width, height=72)
        with pytest.raises(FileNotFoundError):
            for page in document:
                assert all(not path.exists() for path in images)
                with _rendered_page(page) as image:
                    images.append(image)
                    assert pymupdf.Pixmap(str(image)).width == 150 * len(images)
                    if len(images) == 2:
                        image.with_suffix(".missing").read_bytes()
    assert len(images) == 2
    assert all(not path.parent.exists() for path in images)
