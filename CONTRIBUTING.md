# Contributing to nodus-delivery

## Setup

```bash
git clone https://github.com/Masterplanner25/nodus-delivery.git
cd nodus-delivery
pip install -e ".[dev]"     # brings nodus-channels from PyPI
```

## Running tests

```bash
pytest tests/ -q
```

## Code style

- Python 3.11+
- `ChunkStrategy` is a protocol — new chunkers satisfy it by structure,
  not inheritance
- Type hints on all public functions

## Changing the API or the output

Callers build `DeliveryPlan`s and call `DeliveryRouter.send`. Adapters receive
what the router passes to their `send()`. Users also see the chunkers' and
`strip_markdown`'s output as the messages that arrive. Before changing any of
these, read [Compatibility](README.md#compatibility) in the README, and in the PR
say what existing code or messages will change.

## Submitting changes

`main` is protected. Every change goes through a pull request, including the
maintainer's.

1. Fork the repo, or create a branch from `main`.
2. Add tests for any new behaviour.
3. Add an entry under `## [Unreleased]` in `CHANGELOG.md`, in the same PR.
4. Open a pull request saying what changes and why.
5. CI (`.github/workflows/ci.yml`) runs the `test` job:
   - pytest on Python 3.11, 3.12 and 3.13, against the latest nodus-channels
     release;
   - pytest again against nodus-channels 0.1.0, the oldest version
     `dependencies` allows;
   - builds the wheel and sdist and checks them with `twine check`;
   - installs the wheel in a clean venv and routes a message through a minimal
     adapter.

   The PR can merge only when `test` passes and the branch is up to date with
   `main`. Use "Update branch" on the PR if it falls behind.
