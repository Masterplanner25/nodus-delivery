# Changelog

Format: [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).
Versioning: [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

---

## [Unreleased]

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

[0.1.0]: https://pypi.org/project/nodus-delivery/0.1.0/
