# AGENTS.md

Guidance for coding agents working **on** this repository. `CLAUDE.md` is a symlink to this
file. The skill that tells agents how to **use** cards is `src/cards/skill/SKILL.md`.

- **Three documents, each with its own job:**
  - **`docs/design.md` is cards as built.** Read the section for what you're changing; a change
    to how cards works updates the design in the same commit.
  - **`docs/roadmap.md` is what's planned,** step by step. No version numbers until cards is
    ready for someone else; separate commits are enough.
  - **The `cards` paper journal is the work in progress.** Record in it as paper's skill says:
    what was built and decided, what's open.
- **cards' own requirements and design decisions are a deck, `cards`,** in the store. Record
  new ones there with the `cards` command, as its skill says.
- **One Python 3.12 package, `cards`, run as the `cards` command:** installed as a uv tool, or
  `uv run cards` from a checkout. Standard library only: ask before adding a dependency.
- **The store is the contract.** Its layout and `event/1` are described in `src/cards/store.py`
  and `src/cards/model.py`. Changing an event's shape means a new schema version, and reading
  both.
- **Nothing is rewritten.** Events are appended; cards are derived. Every write to a deck
  happens under its lock.
- **Fail closed, and say why.** A bad event, an unknown deck, kind, status or link is refused
  with a message an agent can act on; nothing is silently fixed or guessed.
- **Keep the skill in step.** A command or option the skill teaches changes with the skill.
- **Project-neutral** examples in code, tests and the skill (`cutover`, `example/app`).
- **Tests for every module,** covering malformed input as well as the happy path, isolated from
  the developer's home and store (`tests/helpers.py`).
- **Small:** under about 3,000 lines of code, a skill under about 150 lines.

Style: single quotes, 100-character lines, explicit type hints, ruff for lint and format.

## Commands

- Tests: `uv run python -m unittest discover -s tests -t .`
- Lint and format: `uvx ruff check . && uvx ruff format --check .`
