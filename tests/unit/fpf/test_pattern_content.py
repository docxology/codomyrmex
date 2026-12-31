"""Pattern metadata and complete text survive section breaks."""

from codomyrmex.fpf import FPFParser


def test_content_spans_all_sections_and_stops_at_next_pattern():
    first = """## A.1 - First
*Keywords:* one, two
### Problem
**Builds on:** B.2, C.3
Early text
### Solution
Later text"""
    last = """## A.2 - Second
*Keywords:* three
### Problem
Next problem
### Solution
Next solution"""
    a, b = FPFParser().extract_patterns(first + "\n" + last)
    assert a.content == first
    assert b.content == last
    assert a.keywords == ["one", "two"]
    assert a.dependencies["builds_on"] == ["B.2", "C.3"]
    assert b.keywords == ["three"]
    assert "Early text" in a.sections["problem"]
    assert "Later text" not in a.sections["problem"]
    assert b.sections["solution"].endswith("Next solution")
