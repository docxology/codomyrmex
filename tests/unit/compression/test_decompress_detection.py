"""Public decompression infers the format unless the caller selects one."""

import pytest

from codomyrmex.compression import CompressionError, compress, decompress


@pytest.mark.parametrize(
    ("codec", "level"), [("gzip", 6), ("zip", 6), ("zlib", 6), ("zlib", 3)]
)
def test_decompress_detects_format(codec, level):
    data = b"sample payload" * 20
    assert decompress(compress(data, level=level, format=codec)) == data


def test_decompress_respects_explicit_format():
    with pytest.raises(CompressionError):
        decompress(compress(b"text", format="gzip"), format="zlib")
    with pytest.raises(CompressionError, match="detect"):
        decompress(b"not compressed")
