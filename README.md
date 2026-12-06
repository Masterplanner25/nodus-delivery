# nodus-delivery

**Outbound routing, chunking, and delivery planning for multi-channel AI systems.**

Resolves the right channel adapter for a response, splits long content into
channel-appropriate chunks, and sends each chunk in order. Depends on
[nodus-channels](https://github.com/Masterplanner25/nodus-channels) for the
`ChannelRegistry` and `ChannelAdapter` protocol.

> **Status:** v0.1.0 — published on [PyPI](https://pypi.org/project/nodus-delivery/) (the only release).

---

## Install

```bash
pip install nodus-delivery
```

Requires `nodus-channels>=0.1.0`.

---

## What it provides

| Component | Purpose |
|---|---|
| `DeliveryPlan` | Describes where and how to send a response |
| `ChunkStrategy` | Protocol every chunker satisfies: `chunk(content, max_length) -> list[str]` |
| `SizeChunker` | Split at word boundaries up to a max character count |
| `ParagraphChunker` | Split on paragraph breaks, packing paragraphs up to the max size |
| `MarkdownBlockChunker` | Split between markdown blocks, keeping fenced code blocks whole when they fit |
| `strip_markdown` | Remove markdown formatting → plain text |
| `DeliveryRouter` | Resolve adapter, chunk, and send; build a plan from an inbound message |

---

## Quick start

`DeliveryRouter` sends through any adapter registered in a nodus-channels
`ChannelRegistry`. The adapter below is a stand-in that records what it is
asked to send; in real use, register your Slack, Discord, etc. adapter.

```python
import asyncio
from nodus_channels import ChannelInfo, ChannelRegistry
from nodus_delivery import DeliveryPlan, DeliveryRouter


class PrintAdapter:
    """Minimal adapter: DeliveryRouter only uses channel_id, info and send()."""

    channel_id = "slack"
    info = ChannelInfo(id="slack", display_name="Slack", max_message_length=40)

    def __init__(self):
        self.sent = 0

    async def send(self, content, peer_id, *, thread_id=None, reply_to_id=None, attachments=None):
        self.sent += 1
        print(f"to={peer_id} reply_to={reply_to_id} {content!r}")
        return f"msg-{self.sent}"


registry = ChannelRegistry()
registry.register(PrintAdapter())

router = DeliveryRouter(registry)
plan = DeliveryPlan(channel_id="slack", peer_id="U123", reply_to_id="M789")

message_ids = asyncio.run(
    router.send("A very long response that may need chunking into several messages.", plan)
)
print(message_ids)
```

Output:

```
to=U123 reply_to=M789 'A very long response that may need'
to=U123 reply_to=None 'chunking into several messages.'
['msg-1', 'msg-2']
```

---

## DeliveryPlan

The plan says where to send; the content is passed to `send()` separately.

```python
from nodus_delivery import DeliveryPlan

plan = DeliveryPlan(
    channel_id="slack",       # registry key of the adapter to use
    peer_id="U123",           # recipient (None is sent to the adapter as "")
    thread_id="T456",         # optional: post in a thread
    reply_to_id="M789",       # optional: quote/reply to a message (first chunk sent only)
    chunk_size=2000,          # optional: max chars per chunk; None = adapter's info.max_message_length
    preserve_markdown=False,  # False = strip_markdown() before chunking (default True)
    metadata={"source": "agent"},  # free-form; DeliveryRouter.send() does not read it
)
print(plan)
```

Output:

```
DeliveryPlan(channel_id='slack', peer_id='U123', thread_id='T456', reply_to_id='M789', chunk_size=2000, preserve_markdown=False, metadata={'source': 'agent'})
```

---

## Chunking strategies

Chunkers take no size at construction; the maximum length is passed on each
call as `chunk(content, max_length)`. Any object with that method satisfies
`ChunkStrategy` — no inheritance needed. The built-in chunkers raise
`ValueError` for a `max_length` below 1. Through 0.1.0 they never returned
(#9).

### SizeChunker

Splits at the last space before `max_length`, or hard-splits a word with no
space in range.

```python
from nodus_delivery import SizeChunker

print(SizeChunker().chunk("one two three four five six", 10))
```

Output:

```
['one two', 'three', 'four five', 'six']
```

### ParagraphChunker

Splits on blank lines (`\n\n`) and packs consecutive paragraphs into one chunk
while they fit in `max_length`. A single paragraph longer than `max_length` is
split with `SizeChunker` at `min(max_length, fallback_size)` characters
(`fallback_size` defaults to 4000), so no chunk is longer than `max_length`.
Through 0.1.0 it was split at `fallback_size` alone, so with a `max_length`
below 4000 those pieces broke the limit (#3).

```python
from nodus_delivery import ParagraphChunker

text = "First paragraph.\n\nSecond paragraph.\n\nThird one, a bit longer."
print(ParagraphChunker().chunk(text, 40))
```

Output:

```
['First paragraph.\n\nSecond paragraph.', 'Third one, a bit longer.']
```

### MarkdownBlockChunker

Splits the text into blocks (separated by blank lines; a fenced ` ``` ` or
`~~~` code block is one block, blank lines included) and packs blocks into
chunks while they fit in `max_length`. A block longer than `max_length`,
code blocks included, falls back to `SizeChunker` at
`min(max_length, fallback_size)`, the same way as `ParagraphChunker`. A code
block split that way loses its fences across chunks; one that fits stays whole.

```python
from nodus_delivery import MarkdownBlockChunker

text = "intro\n\n```\ncode line\n\nmore\n```\n\ntail para"
print(MarkdownBlockChunker().chunk(text, 30))
```

Output:

```
['intro\n\n```\ncode line\n\nmore\n```', 'tail para']
```

---

## DeliveryRouter

```python
from datetime import datetime, timezone
from nodus_channels import Message, Peer
from nodus_delivery import MarkdownBlockChunker

inbound = Message(
    id="M1",
    channel_id="slack",
    sender=Peer(id="U123", channel_id="slack"),
    content="hi",
    timestamp=datetime.now(timezone.utc),
    thread_id="T9",
)

# Reply to the sender on the same channel and thread, quoting the message
plan = router.plan_from_message(inbound)   # reply=False leaves reply_to_id unset
print(plan.channel_id, plan.peer_id, plan.thread_id, plan.reply_to_id)

# send() is async: sends all chunks in order and returns one message ID per chunk
ids = asyncio.run(router.send("Here is my response.", plan, chunker=MarkdownBlockChunker()))
print(ids)
```

Output (continuing from the quick start, whose adapter has already sent two
messages):

```
slack U123 T9 M1
to=U123 reply_to=M1 'Here is my response.'
['msg-3']
```

- If no adapter is registered for `plan.channel_id`, `send` raises `KeyError`.
- If the chunk size is below 1 (`plan.chunk_size=0`, or an adapter reporting
  `max_message_length=0`), `send` raises `ValueError` naming where the size came
  from, before chunking or sending anything. Through 0.1.0 it hung (#9).
- `plan.metadata` is not read and not passed to the adapter: it's for the
  caller's own use.
- `chunker=` overrides the strategy for one call; the default is `SizeChunker()`.
- Chunk size is `plan.chunk_size`, else the adapter's `info.max_message_length`,
  else 4000 if reading `info` raises.
- Whitespace-only chunks are skipped, and the first chunk actually sent carries
  `reply_to_id`. Through 0.1.0 it went to the chunk at index 0, so a skipped
  blank first chunk took the reply with it (#7).

---

## strip_markdown

```python
from nodus_delivery import strip_markdown

print(repr(strip_markdown("# Title\n\n**bold**, *italic* and [link](https://example.com)")))
print(repr(strip_markdown("Run `pip install nodus`, then call my_var_name.__init__ and _say it softly_")))
print(repr(strip_markdown("```python\n# setup\ndef f(**kwargs): ...\n```")))
```

Output:

```
'Title\n\nbold, italic and link'
'Run pip install nodus, then call my_var_name.__init__ and say it softly'
'# setup\ndef f(**kwargs): ...'
```

Formatting markers are removed and the text they wrap is kept:
- **Code:** fenced blocks (` ``` ` or `~~~`) and inline code keep their contents
  exactly. Only the fences, the language name and the backticks go, and no other
  rule applies inside code: a `# comment` line in a block is not a header.
- **Underscore emphasis** counts only at word boundaries, so `my_var_name` keeps
  its underscores. A single word between underscores, such as `__init__` or
  `_word_`, is left as written, since in agent output it's more often a name
  than emphasis.

Through 0.1.0, code was deleted with its contents, and `my_var_name` became
`myvarname` (#4).

Useful when delivering to channels that don't render markdown (e.g., SMS,
voice); `DeliveryPlan(preserve_markdown=False)` applies it automatically.

---

## Design

- **One required dependency:** `nodus-channels` for `ChannelRegistry`,
  `ChannelAdapter`, and `Message` types.
- **Protocol-based chunking.** Any object satisfying `ChunkStrategy`
  (`chunk(content, max_length) -> list[str]`) works — no inheritance needed.
- **Async delivery.** `DeliveryRouter.send()` is async; each chunk is
  awaited in sequence to preserve ordering.

---

## Compatibility

Two kinds of code depend on this package: callers of the API, and the channel
adapters the router sends through.

**What the router needs from an adapter**, looked up by `plan.channel_id` in a
nodus-channels `ChannelRegistry`:
- `async send(content, peer_id, *, thread_id=None, reply_to_id=None)` returning
  the platform's message ID. The router passes only these arguments.
- `info.max_message_length`, read only when `plan.chunk_size` is `None`. The
  router uses 4000 if reading it raises.

The router doesn't check the adapter against the `ChannelAdapter` protocol, so
an adapter that has just those members works.

**What counts as breaking for callers:**

| Change | Effect on existing code | Kind |
|---|---|---|
| New `DeliveryPlan` field with a default, at the end | None | Compatible |
| `DeliveryPlan` field without a default, inserted earlier, removed or renamed | Positional or keyword construction breaks | Breaking |
| `DeliveryRouter.send` / `plan_from_message` signature changes | Callers break | Breaking |
| The router calls a new adapter member, or passes `send()` a new argument | Adapters that lack it break | Breaking |
| A chunker or `strip_markdown` produces different output for the same input | Messages look different | Breaking (behaviour) |
| New chunker, function or optional argument | None | Compatible |

Before 1.0, a compatible change takes a patch release and a breaking change a
minor release (0.x → 0.x+1). A breaking change's CHANGELOG entry opens by saying
what breaks.

This package works with every nodus-channels release from 0.1.0 on: CI runs the
suite against the latest release and against 0.1.0. nodus-channels' own CI runs
this suite against its changes.

---

## Development

```bash
pip install -e ".[dev]"     # brings nodus-channels from PyPI
pytest tests/ -q
```

To test against an unreleased nodus-channels, install your checkout of it
editable on top (`pip install -e ../nodus-channels`).

---

## License

MIT — see [LICENSE](LICENSE).
