"""Chunking strategies for splitting long content into channel-size pieces."""
from __future__ import annotations

import re

try:
    from typing import Protocol, runtime_checkable
except ImportError:
    from typing_extensions import Protocol, runtime_checkable  # type: ignore[assignment]


@runtime_checkable
class ChunkStrategy(Protocol):
    """Protocol for all content chunking strategies."""

    def chunk(self, content: str, max_length: int) -> list[str]:
        """Split *content* into chunks no longer than *max_length* characters."""
        ...


def _check_max_length(max_length: int) -> None:
    # Below 1 there is no split point: SizeChunker looped forever, appending
    # empty chunks, and so did the other two through their fallback (#9).
    if max_length < 1:
        raise ValueError(f"max_length must be at least 1, got {max_length}")


class SizeChunker:
    """Split content at word boundaries, never exceeding *max_length* chars per chunk."""

    def chunk(self, content: str, max_length: int) -> list[str]:
        _check_max_length(max_length)
        if not content:
            return []
        if len(content) <= max_length:
            return [content]

        chunks: list[str] = []
        while len(content) > max_length:
            # Find the last space before max_length
            split_at = content.rfind(" ", 0, max_length)
            if split_at <= 0:
                split_at = max_length   # hard split if no space found
            chunks.append(content[:split_at].rstrip())
            content = content[split_at:].lstrip()
        if content:
            chunks.append(content)
        return chunks


class ParagraphChunker:
    """Split on paragraph boundaries first; fall back to SizeChunker for long paragraphs.

    Args:
        fallback_size: Largest piece SizeChunker cuts an oversize paragraph into.
            The piece is never longer than ``max_length`` either: the split is at
            ``min(max_length, fallback_size)``. Through 0.1.0 it was at
            ``fallback_size`` alone, so with a ``max_length`` below it (the
            default is 4000) those pieces broke the limit (#3).
    """

    def __init__(self, fallback_size: int = 4000) -> None:
        self._fallback = SizeChunker()
        self._fallback_size = fallback_size

    def chunk(self, content: str, max_length: int) -> list[str]:
        _check_max_length(max_length)
        if not content:
            return []
        if len(content) <= max_length:
            return [content]

        paragraphs = re.split(r"\n{2,}", content)
        chunks: list[str] = []
        current = ""

        for para in paragraphs:
            para = para.strip()
            if not para:
                continue
            candidate = (current + "\n\n" + para).strip() if current else para
            if len(candidate) <= max_length:
                current = candidate
            else:
                if current:
                    chunks.append(current)
                if len(para) > max_length:
                    # Paragraph itself is too long — fall back to size chunker
                    chunks.extend(self._fallback.chunk(para, min(max_length, self._fallback_size)))
                    current = ""
                else:
                    current = para

        if current:
            chunks.append(current)
        return chunks or [content]


class MarkdownBlockChunker:
    """Preserve code blocks, headers, and list items; split between them.

    Never splits inside a fenced code block that fits in *max_length*.  Falls
    back to SizeChunker when an individual block exceeds it.

    Args:
        fallback_size: Largest piece SizeChunker cuts an oversize block into,
            never more than ``max_length`` (see :class:`ParagraphChunker`).
    """

    def __init__(self, fallback_size: int = 4000) -> None:
        self._fallback = SizeChunker()
        self._fallback_size = fallback_size

    def chunk(self, content: str, max_length: int) -> list[str]:
        _check_max_length(max_length)
        if not content:
            return []
        if len(content) <= max_length:
            return [content]

        # Split into logical blocks (fenced code blocks stay intact)
        blocks = self._split_blocks(content)
        chunks: list[str] = []
        current = ""

        for block in blocks:
            candidate = (current + "\n\n" + block).strip() if current else block
            if len(candidate) <= max_length:
                current = candidate
            else:
                if current:
                    chunks.append(current)
                if len(block) > max_length:
                    chunks.extend(self._fallback.chunk(block, min(max_length, self._fallback_size)))
                    current = ""
                else:
                    current = block

        if current:
            chunks.append(current)
        return chunks or [content]

    @staticmethod
    def _split_blocks(content: str) -> list[str]:
        """Split into logical blocks preserving fenced code blocks."""
        blocks: list[str] = []
        in_fence = False
        current: list[str] = []

        for line in content.split("\n"):
            stripped = line.strip()
            if stripped.startswith("```") or stripped.startswith("~~~"):
                if in_fence:
                    current.append(line)
                    blocks.append("\n".join(current))
                    current = []
                    in_fence = False
                else:
                    if current:
                        blocks.append("\n".join(current))
                        current = []
                    in_fence = True
                    current = [line]
            elif in_fence:
                current.append(line)
            elif not stripped:
                if current:
                    blocks.append("\n".join(current))
                    current = []
            else:
                current.append(line)

        if current:
            blocks.append("\n".join(current))
        return [b for b in blocks if b.strip()]


# ── Markdown stripping ─────────────────────────────────────────────────────────

# Code is set aside before the other rules run and put back afterwards with only
# its fences or backticks removed, so the rules below never touch it (#4).
_FENCED_CODE = re.compile(r"(```|~~~)[^\n]*\n?([\s\S]*?)\n?\1")   # opening line may name a language
_INLINE_CODE = re.compile(r"`([^`]+)`")
_PLACEHOLDER = re.compile(r"\x00(\d+)\x00")


def _underscore_emphasis(match: "re.Match[str]") -> str:
    inner = match.group(2)
    # `__init__`, `_private_`: a lone identifier between underscores is far more
    # often a name than emphasis in agent output, so it is left as written.
    if re.fullmatch(r"\w+", inner):
        return match.group(0)
    return inner


_MD_PATTERNS = [
    (re.compile(r"^#{1,6}\s*", re.MULTILINE), ""),# headers
    (re.compile(r"\*\*(.+?)\*\*"), r"\1"),         # bold
    (re.compile(r"\*(.+?)\*"), r"\1"),             # italic
    # Underscore emphasis only at word boundaries, as CommonMark has it, so
    # `my_var_name` keeps its underscores (#4).
    (re.compile(r"(?<!\w)(__|_)(\S(?:[^\n]*?\S)?)\1(?!\w)"), _underscore_emphasis),
    (re.compile(r"~~(.+?)~~"), r"\1"),             # strikethrough
    (re.compile(r"\[([^\]]+)\]\([^)]+\)"), r"\1"), # links
    (re.compile(r"^[-*+]\s+", re.MULTILINE), ""),  # list bullets
    (re.compile(r"^\d+\.\s+", re.MULTILINE), ""), # numbered lists
    (re.compile(r"^>\s+", re.MULTILINE), ""),      # blockquotes
]


def strip_markdown(content: str) -> str:
    """Remove common markdown formatting, returning plain text.

    Formatting markers go; the text they wrap stays. Code (fenced blocks and
    inline) keeps its contents exactly, only the fences and backticks are
    removed, and no other rule applies inside it. Underscore emphasis is
    recognised only at word boundaries, and a single identifier between
    underscores (``__init__``) is left as written.

    Through 0.1.0 code was deleted with its contents, and ``my_var_name`` lost
    its underscores (#4).
    """
    code: list[str] = []

    def _set_aside(text: str) -> str:
        code.append(text)
        return f"\x00{len(code) - 1}\x00"

    result = _FENCED_CODE.sub(lambda m: _set_aside(m.group(2)), content)
    result = _INLINE_CODE.sub(lambda m: _set_aside(m.group(1)), result)
    for pattern, replacement in _MD_PATTERNS:
        result = pattern.sub(replacement, result)
    # Collapse multiple blank lines (outside code: it is still set aside here)
    result = re.sub(r"\n{3,}", "\n\n", result)
    result = _PLACEHOLDER.sub(lambda m: code[int(m.group(1))], result)
    return result.strip()
