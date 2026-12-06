# nodus-delivery — Claude instructions

## What this is, and where it sits

Outbound delivery for multi-channel AI systems: `DeliveryPlan` (where to send,
`plan.py`), chunkers that satisfy the `ChunkStrategy` protocol plus `strip_markdown`
(`chunker.py`), and `DeliveryRouter`, which resolves a channel adapter, chunks, and sends
each chunk in order (`router.py`). Published to **PyPI** as `nodus-delivery` (0.1.0;
0.2.0 on 2026-12-06, which changed chunker and `strip_markdown` output: #3, #4).

It is a standalone package in the Nodus ecosystem (OpenClaw-derived group in the
language repo's `docs/ecosystem/README.md`):

- It does **not** depend on `nodus-lang`, and it is **not** a registered dependent: the
  language repo's release gate (`C:\dev\Coding Language\tools\nodus_lang_dependents.json`)
  does not run this suite.
- Its one required dependency is **`nodus-channels>=0.1.0`** (`C:\dev\nodus-channels`):
  `ChannelRegistry.get()`, the adapter's `send()` and `info.max_message_length`, and the
  `Message` type that `plan_from_message` reads. A change to those in nodus-channels
  breaks this package.
- `C:\dev\claw` (repo `infinityclaw`) lists it as a dependency but does not import it.

## Running and testing

```powershell
cd C:\dev\nodus-delivery
& "C:/dev/Coding Language/.venv/Scripts/python.exe" -m pytest -q
```

The language repo's `.venv` has this package and `nodus-channels` installed editable from
their checkouts, so the tests run against the **local** nodus-channels, not the published
one. `pytest-asyncio` is required (`asyncio_mode = "auto"` in `pyproject.toml`).

**CI** (`.github/workflows/ci.yml`, since 2026-12-06) runs one job, `test`, on every push
and PR. It tests against the **published** nodus-channels, which a local run doesn't:
- pytest on Python 3.11, 3.12 and 3.13, the versions the classifiers list, against the
  latest nodus-channels on PyPI. A new classifier needs a matching version in the job.
- pytest again against nodus-channels 0.1.0, the floor `dependencies` declares. Raise
  the floor in `pyproject.toml` and in this step together.
- `build` + `twine check`.
- From `/tmp`, an install of the wheel in a clean venv, checking three things: it
  brings nodus-channels, it ships `py.typed` and `LICENSE`, and a minimal adapter
  receives two chunks from `DeliveryRouter.send`.

`test` is the required status check on `main`, with branches up to date, and the
protection applies to admins. If the job is renamed, the protection rule has to change
with it. nodus-channels' CI also runs this suite (its `dependents` job), so a change
there that breaks this package shows up on that PR.

Ruff is not configured here and `ruff check .` is not clean (an unused import in a test).
It is not a gate in this repo; do not read its output as a regression you caused.

## Rules

- **The code is the API.** Until 2026-12-05 the README's examples and the 0.1.0
  CHANGELOG entry described an API that never shipped; both were rewritten against the
  code that day, with every README block run. The real API:
  `DeliveryRouter(registry)` and `await router.send(content, plan, *, chunker=None)`
  (there is no `deliver()` and no `default_chunker`); `DeliveryPlan` has no `content`
  or `strip_md` field, but has `chunk_size` and `preserve_markdown` (default `True`);
  chunkers take no size argument at construction and are called as
  `chunk(content, max_length)`; `plan_from_message(source, *, reply=True)` takes no
  content. Read the module before writing an example or a test, and run any README
  block you change.
- When `plan.chunk_size` is `None`, the router uses the adapter's
  `info.max_message_length`, falling back to 4000 on any exception reading it.
- Whitespace-only chunks are skipped, and the first chunk *sent* carries `reply_to_id`
  (not the chunk at index 0: #7).

## Version

One place: `pyproject.toml` (`version =`). There is no `__version__` and no test that pins
it.

## Release

1. `CHANGELOG.md` `[Unreleased]` → `[X.Y.Z] - date`; bump `pyproject.toml`. If the
   release needs a newer nodus-channels, raise the floor in `dependencies` and publish
   nodus-channels first.
2. Run the suite. PR to `main` and merge it (`main` requires a PR).
3. Clear `dist/` and `build/` (they hold the 0.1.0 build), then from a clean tree:
   `python -m build` → `python -m twine check dist/*`.
4. Because the local suite runs against the editable nodus-channels, confirm the release
   commit's CI run passed. It tests against the published nodus-channels, the latest
   and the 0.1.0 floor.
5. `python -m twine upload dist/nodus_delivery-X.Y.Z*` (account-scoped token in
   `~/.pypirc`). **Never write a token into any file in any repo.**
6. Tag `vX.Y.Z` and create the GitHub release **only after** the upload succeeds. No tag
   or GitHub release exists for 0.1.0; the CHANGELOG link points at PyPI. `v0.2.0` has
   both.
7. `pip install nodus-delivery==X.Y.Z` in a fresh venv to confirm. PyPI's JSON API and
   simple index lag for minutes after an upload; that is not a failed upload.

## Repo mechanics

- **Default branch is `main`**, and merging requires a PR. Branch, PR, the user merges.
- Commit with the `Co-Authored-By: Claude <model you are running> <noreply@anthropic.com>`
  trailer.
- A commit or PR body with `fix`/`close`/`resolve` before `#N` closes issue N on merge,
  even after "not". Only use them for issues the change resolves.
- `CHANGELOG.md` entries go in `[Unreleased]` in the same PR as the change.
- `Session Handoff Summary.md` at the root is gitignored: local notes on where work
  stopped, never committed.
- Write files containing backslashes with the editor tools, not shell heredocs.
