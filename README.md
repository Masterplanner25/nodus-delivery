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
    reply_to_id="M789",       # optional: quote/reply to a message (first chunk only)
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
`ChunkStrategy` — no inheritance needed.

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
split with `SizeChunker` at `fallback_size` (default 4000) characters, **not**
at `max_length`, so with a `max_length` below `fallback_size` such chunks can
exceed `max_length`.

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
code blocks included, falls back to `SizeChunker` at `fallback_size` (default
4000), the same way as `ParagraphChunker`.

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
- `chunker=` overrides the strategy for one call; the default is `SizeChunker()`.
- Chunk size is `plan.chunk_size`, else the adapter's `info.max_message_length`,
  else 4000 if reading `info` raises.
- Only the first chunk carries `reply_to_id`; whitespace-only chunks are skipped.

---

## strip_markdown

```python
from nodus_delivery import strip_markdown

print(repr(strip_markdown("# Title\n\n**bold**, *italic* and [link](https://example.com)")))
print(repr(strip_markdown("**bold** and `code` and [link](url)")))
```

Output:

```
'Title\n\nbold, italic and link'
'bold and  and link'
```

Note what the second line shows: fenced code blocks and inline code are
**removed with their contents**, not unwrapped. `_..._` is treated as italics,
so `my_var_name` becomes `myvarname`.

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

## Development

```bash
pip install -e ".[dev]"
# Also install nodus-channels for tests:
pip install -e "C:/dev/nodus-channels"
pytest tests/ -q
```

---

## License

MIT — see [LICENSE](LICENSE).
