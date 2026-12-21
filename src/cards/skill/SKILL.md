---
name: cards
description: 'Use when the developer keeps the planning for a piece of work as cards (the `cards` command is on the PATH): at the start of a session on planned work, to read what is unresolved and shaky; whenever a question is raised or answered, a fact found, an assumption made or checked, a decision taken or replaced, an issue or risk found, or a requirement stated, to record it straight away; and when asked to "add a card", "what is open", "what is shaky", "what stands before <milestone>", "check the requirements", or to ingest a document or notes into a deck.'
metadata:
  cards-requires: '>=0.0,<0.1'
---

# cards

The developer keeps the planning for each piece of work in a **deck** of cards: questions, facts,
assumptions, decisions, options, issues, risks, tasks, milestones, needs and requirements, each
with a status, linked to the cards it rests on, answers or replaces. paper (if used) records what
happened; cards holds what still has to be decided or done, and why. A card never refers to a
paper journal: decks may be shared, journals aren't.

You record and refine cards; the developer configures. Never run `cards deck …` yourself.

## At the start of a session

```sh
cards status            # the deck at a glance, and what each view finds
cards next --json       # unresolved cards by the milestone they are due before
cards shaky --json      # what is in force on unsettled ground
```

If no deck is found, ask the developer which deck; give `--deck <key>` (`-d`) on every command,
or give them `cards deck map <key> <folder>` to run.

## Record as you go

```sh
cards add <kind> '<text>' [--status s] [--note '…'] [--source '…'] [--evidence '…']
          [--date YYYY-MM-DD] [--checked YYYY-MM-DD] [--accept '…'] [--link <rel>:<id>]...
```

- **Capture first.** Kind and text are enough; add links when you know them. An unlinked card
  appears under "to triage" in `cards check` until it is placed.
- **The text** is one or two sentences that stand on their own: what it is, where, and why it
  matters, for a reader who wasn't here. A card whose first sentence can't stand alone is two
  cards, or not yet understood. Name things fully; no shorthand.
- **Pick the kind by what the card is,** not by what to do about it:
  - `question`: something to settle. `option`: one possible answer, `--link for:<question>`.
  - `fact`: true as of a date, with `--checked` and `--evidence`. `assumption`: believed, unchecked.
  - `decision`: what was chosen and why (the why in `--note`). Recording one already taken,
    give `--status decided` (or `provisional`) and `--date`.
  - `issue`: something wrong now. `risk`: something that may go wrong. `task`: work to do.
  - `milestone`: a point the work is organised around, ordered with `after`.
  - `need`: why something is wanted. `requirement`: what the result must do, `--link
    derives-from:<need>`, with `--accept` when it can be tested.
- **Link what you know:** `rests-on` (holds only if the target does), `answers`, `for`,
  `supersedes`, `conflicts`, `resolves`, `satisfies`, `derives-from`, `part-of`, `due`
  (a milestone), `after`, `see`. Add later with `cards link <id> <rel> <target>...`.
- **Sources and evidence:** where a card came from (a document and section, a meeting, a
  dated note) and what shows it (a file and line, a commit, an issue, a query). Never invent
  either.

## Keep the deck true

```sh
cards mark <id> <status> ['<why>']     # a reason, unless it is settled or done
cards edit <id> --text '…' --why '…'   # reword, re-date (--checked) or add --accept
cards note <id> '…' [--source …]       # reasoning, or where more came from
```

- **When a question is answered,** add the answering card (`--link answers:<question>`), then
  mark the question `answered`. When an option is chosen, mark it `chosen` and the others
  `rejected` with why.
- **Replace, don't rewrite.** When a decision changes, add the new one with `--link
  supersedes:<old>` and mark the old `superseded`. The old card stays as history.
- **Re-check facts.** When you confirm a fact still holds, `cards edit <id> --checked <today>`;
  when it no longer does, mark it `stale` or `wrong` and say why.
- **Verify assumptions** by checking them, then mark `confirmed` or `wrong` with the evidence.
- **Duplicates:** keep the better card, link the other `merged-into` it and mark it `dropped`.
  **Too big:** add the pieces with `--link split-from:<id>` and drop or keep the original.

## Answer from the deck

Read the views as JSON and answer in plain words, naming cards by id:

- "What's open / what stands before X": `cards next`, `cards list --kind …`.
- "What could be wrong": `cards shaky`; then say what checking each weak ground would take.
- "What changed": `cards list --all --since <date>`; a card's story: `cards history <id>`.
- "Everything about the database" (or any part of the application): cards have no labels.
  Read the cards (`cards list --all --json`) and group them by what they say, as the
  application is now; say which cards you placed by judgement.
- "Are the requirements consistent": `cards requirements`, then read the live requirements
  together for contradictions no link records, and propose `conflicts` links.
- A report for a person: `--format markdown`, one document, or write it from the JSON.
- To browse the deck: `cards html ~/Documents/<deck>.html` (never in a hidden folder), then
  give the developer the path.

`cards check` lists the deck's own problems: fix what you can (link the answer, mark the
superseded card) and tell the developer the rest.

## Ingest a document, notes or a journal

1. Read it all first. Check the deck for what it already holds (`cards list --all --json`).
2. One card per claim, question, decision, risk, issue or task. Carry over dates, evidence and
   the source (`--source '<document> "<section>"'`).
3. An item the deck already has: add the source to the existing card (`cards note <id>
   --source …`), don't add a duplicate. A contradiction: add the new card with `--link
   conflicts:<id>` and say so.
4. "Updated …" paragraphs become new cards that supersede the old.
5. Skip the work log (what was done, when): that is paper's, or git's.
6. Finish with `cards check` and `cards shaky`, and report what the ingest found: answered
   questions still open elsewhere, decisions replaced without a trace, conflicts, gaps.

## Tests from requirements

A test written for an accepted requirement carries the requirement's text in its docstring and a
line `cards: <deck>#<id>`. To find requirements without tests, search the project for
`cards: <deck>#` and compare with `cards requirements --json` (its test sources).

## Never

- Put secrets, tokens or personal data from production on a card: a deck may be shared.
- Edit the store's files: use the `cards` command, which validates and locks.
- Run `cards deck …`: creating and mapping decks is the developer's.
- Refer to a paper journal from a card.
