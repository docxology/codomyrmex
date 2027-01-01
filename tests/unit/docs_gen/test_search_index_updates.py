"""Replacing a page must detach all old title, body and tag tokens."""

from codomyrmex.docs_gen.search_index import SearchIndex


def test_replace_then_remove_keeps_only_live_postings():
    index = SearchIndex()
    tags = ["oldtag"]
    index.add("page", title="Former", content="shared oldbody", tags=tags)
    tags.clear()
    index.add("other", content="shared")
    index.add("page", title="Current", content="newbody", tags=["newtag"])
    assert index.doc_count == 2
    assert [hit.doc_id for hit in index.search("shared")] == ["other"]
    assert index.search("former oldbody oldtag") == []
    assert [hit.doc_id for hit in index.search("newbody newtag")] == ["page"]

    assert index.remove("page")
    assert index.search("oldbody oldtag current newtag") == []
    assert [hit.doc_id for hit in index.search("shared")] == ["other"]
