# cards: roadmap

What is planned, step by step. Each step lands as separate commits; there are no version numbers
until cards is ready for someone else to use. What is built is in [design.md](design.md).

## Built

**Step 1: record and read.** The store (an event log per deck), the model of kinds, statuses and
links, `add`, `mark`, `edit`, `note`, `link`, `unlink`, `show`, `list`, the `deck` commands,
`--json` everywhere, failing closed.

**Step 2: views by kind.** `status`, `next` (with `due` through `part-of`), `shaky` (with facts
stale by date), `requirements`, `check`, `history`, and markdown for every view.

**Step 3: the skill.** The skill and `cards skills install`.

**Step 4: browsing.** `cards html`: the deck as one page, browsed by following links.

## Next: a trial on real work

Use a deck for real, on a migration as it continues:

- Ingest the operations group's rollout plan, which describes the server changes but not how the
  application, and the services it uses or runs, fit into them. The test: whether the views show
  the gaps between that plan and what the deck already knows.
- Keep the deck current through the skill for two weeks. The test: whether `next` and `shaky` are
  read, and whether the tracker and the notes stop being updated.
- Fix friction as it is found. Known so far: a decision recorded after it was taken defaults to
  `proposed`.

## Open questions

- **Listing across decks.** The notes page used before covered all projects; paper left listing
  across journals out as too much to read. Wait for the need.
- **Who uses which tool.** paper and cards may be used by different roles, development and project
  management. paper as a team tool is for later, if at all.
- **Contradictions no link records.** Found by an agent reading the deck; whether that becomes
  part of a routine pass, and how often.
- **Generating tests** from accepted requirements is left until the docstring convention has been
  used by hand.
