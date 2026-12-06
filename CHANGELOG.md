# Changelog

Format: [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).
Versioning: [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

---

## [Unreleased]

---

## [0.2.0] — 2026-12-06

**Messages can come out differently for the same input:** an oversize paragraph
or block is now split at `max_length` (#3), and `strip_markdown` keeps code and
identifiers it used to delete or mangle (#4). Under the README's Compatibility
rules these are behaviour changes, which is why this is a minor release.

### Fixed

- **#3: `ParagraphChunker` and `MarkdownBlockChunker` produced chunks longer than
  `max_length`.** A paragraph or block longer than `max_length` was handed to
  `SizeChunker` at `fallback_size` (default 4000) instead of `max_length`. So with a
  channel limit below 4000 (a `chunk_size` of 2000, Discord, SMS), those chunks
  broke the limit `ChunkStrategy` promises, and the platform rejected or truncated
  them. They're now split at `min(max_length, fallback_size)`. `fallback_size`
  keeps its meaning as an upper bound on those pieces. The test that should have
  caught it asserted `len(chunk) <= 15 or True`.
- **#4: `strip_markdown` deleted code and mangled identifiers.** It replaced fenced
  code blocks and inline code with nothing, contents included, and treated any pair
  of underscores as emphasis. So with `preserve_markdown=False`,
  ``Run `pip install nodus` then:`` arrived as `Run  then:`, and `my_var_name` as
  `myvarname`. Now:
  - **Code** keeps its contents exactly. Only the fences, language name and
    backticks are removed, and no other rule touches the inside of code (a
    `# comment` line in a block stays).
  - **Underscore emphasis** counts only at word boundaries, so `my_var_name` keeps
    its underscores.
  - **A single word between underscores** (`__init__`, `_word_`) is left as
    written. Multi-word `_emphasis_` and `__strong__` are still stripped.
- **#7: `DeliveryRouter.send` dropped `reply_to_id` when the first chunk was blank.**
  It attached the reply to the chunk at index 0, but whitespace-only chunks are
  skipped. So when chunk 0 was blank (for example `SizeChunker` on content starting
  with more whitespace than `max_length`), no message quoted the original. The first
  chunk actually sent now carries it.
- **#9: a chunk size below 1 hung forever.** With `max_length <= 0`, `SizeChunker`
  found no split point and looped, appending empty chunks. `ParagraphChunker` and
  `MarkdownBlockChunker` reached the same loop through their fallback. So
  `DeliveryPlan(chunk_size=0)`, or an adapter reporting `max_message_length=0`,
  hung `DeliveryRouter.send` with nothing sent and no error. Now:
  - the three chunkers raise `ValueError` for `max_length < 1`, whatever the
    content;
  - `send` raises `ValueError` before chunking, naming where the size came from
    (`plan.chunk_size` or the adapter's `info.max_message_length`), so a custom
    chunker never receives it.
- **#5: `DeliveryPlan.metadata` was documented as passed to the adapter.** Its
  docstring said "Channel-specific extras passed through to the adapter", but the
  router never read it. The behaviour is unchanged, since passing it through would
  add an argument every adapter's `send()` must accept. The docstring now says it is
  free-form data for the caller, which the README already said, and a test pins that
  the adapter never receives it.

### Added

- **`py.typed`.** The package already had type hints, but without this marker mypy
  and other type checkers ignored them in an installed copy.
- **PyPI metadata.** Adds classifiers (Python 3.11–3.13, `Framework :: AsyncIO`,
  `Typing :: Typed`), keywords, and Changelog and Issues links. `license` is now the
  SPDX expression `"MIT"` rather than the deprecated `{ text = ... }` table.
- **README: "Compatibility".** Lists what the router needs from an adapter, and which
  changes to the API or the chunkers' output break existing code.

### Changed

- **README and CONTRIBUTING development setup.** `pip install -e ".[dev]"` alone
  brings nodus-channels from PyPI. The README told contributors to install it from
  `C:/dev/nodus-channels`, a path on the maintainer's machine.

---

## [0.1.0] — 2026-05-30

Initial release.

### Added

> Corrected 2026-12-05: the entry as first written described an API that did
> not ship (`DeliveryPlan.content`, `deliver(plan)`, chunkers sized at
> construction). The list below is checked against the published 0.1.0 wheel,
> whose sources are identical to `main` at the time of correction.

- **`DeliveryPlan`** — delivery descriptor. Fields: `channel_id`, optional
  `peer_id`, `thread_id`, `reply_to_id`, `chunk_size` (None = adapter's
  `info.max_message_length`), `preserve_markdown` (default True; False strips
  markdown before chunking), `metadata`.

- **`ChunkStrategy`** — protocol: `chunk(content: str, max_length: int) -> list[str]`.

- **`SizeChunker`** — splits at word boundaries up to `max_length` per chunk.

- **`ParagraphChunker(fallback_size=4000)`** — packs blank-line-separated
  paragraphs up to `max_length`; a paragraph longer than `max_length` is split
  by `SizeChunker` at `fallback_size`.

- **`MarkdownBlockChunker(fallback_size=4000)`** — packs blank-line-separated
  blocks, keeping each fenced code block as one block; a block longer than
  `max_length` is split by `SizeChunker` at `fallback_size`.

- **`strip_markdown(content)`** — removes markdown formatting (and code
  blocks and inline code, with their contents) to produce plain text.

- **`DeliveryRouter(registry)`** — resolves a `ChannelAdapter` from a
  `ChannelRegistry`, chunks the content, and sends each chunk in order.
  `await send(content, plan, *, chunker=None) -> list[str]` (message IDs;
  `KeyError` for an unregistered channel). `plan_from_message(source, *,
  reply=True)` builds a `DeliveryPlan` that replies to the inbound message's
  sender on the same channel and thread.

- **27 tests** across three test files (chunker, plan, router).

- **One required dependency:** `nodus-channels>=0.1.0`.

[0.2.0]: https://github.com/Masterplanner25/nodus-delivery/releases/tag/v0.2.0
[0.1.0]: https://pypi.org/project/nodus-delivery/0.1.0/
