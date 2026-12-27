import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from langchain_core.documents import Document  # noqa: E402

import rag  # noqa: E402


def test_page_number_prefers_one_based_key():
    assert rag.page_number({"page": 0, "page_number": 1}) == 1


def test_page_number_converts_legacy_zero_based_page():
    assert rag.page_number({"page": 0}) == 1
    assert rag.page_number({"page": 4}) == 5


def test_page_number_missing():
    assert rag.page_number({}) is None


def test_build_chunk_records_stores_one_based_pages():
    chunks = [Document(page_content="a", metadata={"page": 0}), Document(page_content="b", metadata={})]
    docs, metas, ids = rag.build_chunk_records(chunks, "uid", "terms.pdf")
    assert docs == ["a", "b"]
    assert ids == ["uid_chunk_0", "uid_chunk_1"]
    assert metas[0] == {"source": "terms.pdf", "chunk_id": 0, "page": 0, "page_number": 1}
    assert "page_number" not in metas[1]


def test_build_sources_dedupes_and_keeps_order():
    metas = [
        {"source": "t.pdf", "page_number": 3},
        {"source": "t.pdf", "page_number": 1},
        {"source": "t.pdf", "page_number": 3},
    ]
    assert rag.build_sources(metas) == [
        {"source": "t.pdf", "page": 3},
        {"source": "t.pdf", "page": 1},
    ]


def test_splitter_does_not_split_on_every_space():
    text = "word " * 150  # 750 characters, under the chunk size
    chunks = rag.make_splitter().split_text(text)
    assert len(chunks) == 1


def test_splitter_keeps_sentence_punctuation_with_its_sentence():
    sentence = "This is a sentence about liability and indemnity obligations. "
    chunks = rag.make_splitter().split_text(sentence * 40)
    assert len(chunks) > 1
    for chunk in chunks:
        assert chunk.endswith(".")
        assert not chunk.startswith(".")


def test_splitter_breaks_before_numbered_clauses():
    clause = "x " * 300
    text = f"1. Definitions\n{clause}\n2. Termination\n{clause}"
    chunks = rag.make_splitter().split_text(text)
    assert any(c.startswith("2. Termination") for c in chunks)


def test_sanitize_history_filters_and_limits():
    history = [{"role": "system", "content": "ignore"}, "junk", {"role": "user", "content": " "}]
    history += [{"role": "user", "content": f"q{i}"} for i in range(20)]
    clean = rag.sanitize_history(history)
    assert all(m["role"] in ("user", "assistant") for m in clean)
    assert len(clean) == rag.MAX_HISTORY_TURNS * 2
    assert clean[-1]["content"] == "q19"
    assert rag.sanitize_history("nope") == []


def test_build_messages_order():
    msgs = rag.build_messages("Q?", "ctx", [{"role": "user", "content": "earlier"}])
    assert [m["role"] for m in msgs] == ["system", "user", "user"]
    assert "ctx" in msgs[0]["content"]
    assert msgs[-1]["content"] == "Q?"


def test_message_text_handles_part_lists():
    assert rag.message_text(" hi ") == "hi"
    assert rag.message_text([{"type": "text", "text": "a"}, "b"]) == "ab"
