import pytest
from nodus_delivery import (
    MarkdownBlockChunker,
    ParagraphChunker,
    SizeChunker,
    strip_markdown,
)


# ── SizeChunker ───────────────────────────────────────────────────────────────

def test_size_chunker_empty():
    assert SizeChunker().chunk("", 100) == []


def test_size_chunker_fits_in_one():
    result = SizeChunker().chunk("hello world", 100)
    assert result == ["hello world"]


def test_size_chunker_splits_at_word():
    result = SizeChunker().chunk("hello world foo", max_length=11)
    for chunk in result:
        assert len(chunk) <= 11


def test_size_chunker_all_chunks_within_limit():
    content = "word " * 100
    result = SizeChunker().chunk(content, 20)
    for chunk in result:
        assert len(chunk) <= 20


def test_size_chunker_reassembles_losslessly():
    content = "apple banana cherry date elderberry fig grape"
    result = SizeChunker().chunk(content, 15)
    joined = " ".join(result)
    # All words should be present
    for word in content.split():
        assert word in joined


# ── ParagraphChunker ──────────────────────────────────────────────────────────

def test_paragraph_chunker_empty():
    assert ParagraphChunker().chunk("", 100) == []


def test_paragraph_chunker_fits_in_one():
    result = ParagraphChunker().chunk("hello\n\nworld", 100)
    assert len(result) == 1


def test_paragraph_chunker_splits_on_paragraphs():
    content = "Para one.\n\nPara two.\n\nPara three."
    result = ParagraphChunker().chunk(content, 15)
    assert len(result) >= 2
    for chunk in result:
        assert len(chunk) <= 15


def test_paragraph_chunker_respects_limit():
    content = "short\n\nshort\n\nshort"
    result = ParagraphChunker().chunk(content, 100)
    assert len(result) == 1   # all fit together


# ── MarkdownBlockChunker ──────────────────────────────────────────────────────

def test_markdown_block_chunker_preserves_code_block():
    content = "Intro\n\n```python\nx = 1\n```\n\nOutro"
    result = MarkdownBlockChunker().chunk(content, 200)
    all_content = "\n".join(result)
    assert "```python" in all_content
    assert "x = 1" in all_content


def test_markdown_block_chunker_fits_in_one():
    content = "# Header\n\nShort content."
    result = MarkdownBlockChunker().chunk(content, 200)
    assert len(result) == 1


# ── strip_markdown ────────────────────────────────────────────────────────────

def test_strip_removes_bold():
    assert "**hello**" not in strip_markdown("**hello**")
    assert "hello" in strip_markdown("**hello**")


def test_strip_removes_italic():
    result = strip_markdown("*italic text*")
    assert "*" not in result
    assert "italic text" in result


def test_strip_removes_headers():
    result = strip_markdown("# My Header\n\nContent")
    assert "#" not in result
    assert "My Header" in result


def test_strip_removes_links():
    result = strip_markdown("[click here](https://example.com)")
    assert "click here" in result
    assert "https://" not in result


def test_strip_removes_code():
    result = strip_markdown("`inline code`")
    assert "`" not in result


def test_strip_plain_text_unchanged():
    text = "Just plain text without any formatting."
    assert strip_markdown(text) == text


# ── #4: strip formatting, keep the text it wraps ──────────────────────────────

def test_strip_keeps_code_contents():
    # Through 0.1.0: 'Run  then:\n\nDone.'
    text = "Run `pip install nodus` then:\n\n```\nnodus run main.nd\n```\nDone."
    assert strip_markdown(text) == "Run pip install nodus then:\n\nnodus run main.nd\nDone."


def test_strip_keeps_underscores_in_identifiers():
    # Through 0.1.0: 'set myvarname and init'
    assert strip_markdown("set my_var_name and __init__") == "set my_var_name and __init__"
    assert strip_markdown("_word_ and __init__.py and _private_var") == (
        "_word_ and __init__.py and _private_var")


def test_strip_still_removes_underscore_emphasis_around_phrases():
    assert strip_markdown("_emphasised words_ and __strong words__") == (
        "emphasised words and strong words")


def test_strip_leaves_code_untouched_by_other_rules():
    block = "# a comment\n- not a bullet\n1. not a list\n> not a quote\ndef f(**kwargs): return a_b_c"
    assert strip_markdown("```python\n" + block + "\n```") == block
    assert strip_markdown("x `a*b*c` y *it*") == "x a*b*c y it"


def test_strip_keeps_blank_lines_inside_code():
    assert strip_markdown("~~~\nraw\n\n\n\nkept\n~~~") == "raw\n\n\n\nkept"


# ── #3: an oversize paragraph or block is split at max_length ─────────────────

_LONG_PARA = ("word " * 1000).strip()          # 4999 chars, one paragraph


@pytest.mark.parametrize("chunker", [ParagraphChunker(), MarkdownBlockChunker()],
                         ids=lambda c: type(c).__name__)
@pytest.mark.parametrize("max_length", [10, 100, 2000, 3999, 4000, 6000])
def test_no_chunk_exceeds_max_length(chunker, max_length):
    content = "short intro\n\n" + _LONG_PARA + "\n\nshort outro"
    chunks = chunker.chunk(content, max_length)
    # Through 0.1.0 the long paragraph was cut at fallback_size (4000).
    assert max(len(c) for c in chunks) <= max_length
    # Nothing lost or reordered: the words come back in order.
    assert " ".join(chunks).split() == content.split()


@pytest.mark.parametrize("cls", [ParagraphChunker, MarkdownBlockChunker])
def test_a_smaller_fallback_size_still_limits_the_pieces(cls):
    chunks = cls(fallback_size=50).chunk("intro\n\n" + _LONG_PARA, 1000)
    assert chunks[0] == "intro"
    assert max(len(c) for c in chunks[1:]) <= 50


def test_an_oversize_code_block_is_split_at_max_length():
    code = "```\n" + "\n".join(f"line {i} " * 5 for i in range(200)) + "\n```"
    chunks = MarkdownBlockChunker().chunk("intro\n\n" + code, 300)
    assert chunks[0] == "intro"
    assert max(len(c) for c in chunks) <= 300


# ── #9: a max_length below 1 raises instead of looping forever ─────────────────

import subprocess
import sys


_BELOW_ONE = """
from nodus_delivery import MarkdownBlockChunker, ParagraphChunker, SizeChunker
for cls in (SizeChunker, ParagraphChunker, MarkdownBlockChunker):
    for max_length in (0, -5):
        for content in ("abc def", "", "x" * 50):
            try:
                cls().chunk(content, max_length)
                print(cls.__name__, max_length, len(content), "returned")
            except ValueError as exc:
                print(cls.__name__, max_length, len(content), exc)
"""


def test_a_max_length_below_one_raises_and_never_hangs():
    # In a subprocess with a time limit: through 0.1.0 a max_length below 1
    # looped forever, and a regression must fail the suite, not hang it.
    try:
        out = subprocess.run([sys.executable, "-c", _BELOW_ONE],
                             capture_output=True, text=True, timeout=20)
    except subprocess.TimeoutExpired:
        pytest.fail("a chunker hung on a max_length below 1 (#9)")
    lines = out.stdout.splitlines()
    assert len(lines) == 18, out.stdout + out.stderr
    for line in lines:
        name, max_length, length, result = line.split(" ", 3)
        assert result == f"max_length must be at least 1, got {max_length}", line
