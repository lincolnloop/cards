# cards: design

cards keeps the planning for a piece of work as cards in a deck: the questions, facts,
assumptions, decisions, options, issues, risks, requirements and tasks that have to be got right
before the work can be done, each typed, with a status, and linked to the cards it rests on,
answers or replaces. It answers "what do we know, what have we decided, on what grounds, and what
still has to be settled", for the developer and for the agents working with them.

This describes cards as built. What is planned is in [roadmap.md](roadmap.md); the work in
progress is recorded in the `cards` paper journal. A change to how cards works updates this
document in the same commit.

## 1. The problem

Information recorded while working is easy to write down and hard to keep up to date. On a
platform migration, the questions, facts and decisions lived in thirty documents and an outliner
journal of 430 blocks. Reviewing them showed the same failures again and again:

- **Answered questions still read as open.** Seven questions in the journal had been
  answered elsewhere.
- **Decisions are replaced without a trace.** A decision of 7 December (three queues) was
  replaced three days later; the journal and the tracker don't say so.
- **The same thing is said in several places, and drifts.** A tracker item contradicted a
  decision made in the journal.
- **Nothing says when a fact was last checked, or what rests on it.**
- **Nobody can ask a question of the whole:** which decisions rest on something unchecked, what
  stands before the next milestone, which requirements have no acceptance criterion.

GitHub issues are too heavy for this: planning produces dozens of half-formed questions, too rough
to share and too many to file. One issue with a checklist can't be managed.

## 2. What cards is, and is not

cards is:

- **A planning tool.** paper records what happened; cards holds what still has to be decided or
  done, and why. They can be used apart or together.
- **Like an investigation board:** every kind of card for a piece of work in one deck, with the
  links showing how they connect, and views that pick out what to look at.
- **Personal.** No server, no network, no accounts. A deck can be shared as a git repository.
- **For agents first, people second.** The store is JSON; people read views rendered from it.
- **Recorded through one command line,** by people and agents alike, unobtrusively: kind and
  text are enough to capture a card, and structure is added later.

cards is not:

- **An issue tracker.** When a card becomes well-defined work, it goes where the work is
  tracked: an issue, a pull request, paper.
- **Linked to paper.** A deck may be shared and a journal never is, so a card never refers to a
  journal. A paper entry may name a card (`cutover#c-46k2`).
- **Dependent on another program.** An outliner could hold cards, but anything that has to be
  running is a record lost when it isn't.

## 3. Lessons from the trial

A trial turned three migration documents and an outliner page into 186 cards:

- **The CRC rule makes writing better.** A card's first sentence says what it is and reads on its
  own. A card that can't is usually two cards, or not yet understood.
- **The views find what reading misses.** Decisions resting on unverified assumptions, questions
  nobody had asked, items open for weeks with nobody on them.
- **It isn't smaller.** The gain is structure, not volume, so the views are the product.
- **Long reasoning doesn't split.** It stays as notes on a card.
- **Writing structure by hand is tedious.** Capture has to be cheap and refining an agent's job.
- **How a card is read depends on its kind, not on its deck.** Requirements need different views
  from a migration plan, but both belong in a project's one deck.

## 4. The model

**Deck.** The cards for one piece of work, with a short key (`cutover`) and a title.

**Card.** One claim, question, decision or piece of work: its **kind**, its **status**, its
**text** (one or two sentences that stand on their own), and optionally a **date** (when it was
decided or happened), **checked** (for a fact: when it was last checked), **accept** (for a
requirement: its acceptance criterion), **notes** (the reasoning), **sources** (where it came
from) and **evidence** (what shows it). A card has a random id, `c-7f3a`, unique in its deck.

**Kinds and statuses.** The first status is a new card's default. Each status belongs to a
class, which is what the views read:

| Kind | Statuses (class) |
|---|---|
| question | open, answered (closed), deferred (parked), dropped (closed) |
| fact | current (settled), stale (open), wrong, dropped (closed) |
| assumption | unverified (open), confirmed (settled), wrong, dropped (closed) |
| decision | proposed (open), provisional, decided (settled), superseded, dropped (closed), deferred (parked) |
| option | proposed (open), chosen (settled), rejected, dropped (closed), deferred (parked) |
| task | open, blocked (open), done, dropped (closed), deferred (parked) |
| issue | open, resolved, dropped (closed), deferred (parked) |
| risk | open, accepted (settled), mitigated, dropped (closed), deferred (parked) |
| milestone | planned (settled), reached, dropped (closed) |
| need | current (settled), met, dropped (closed) |
| requirement | proposed (open), accepted (settled), rejected, superseded, dropped (closed), deferred (parked) |

A card is **unresolved** when its class is open or parked.

**Links,** read as "card *rel* target". Some accept only certain kinds of target:

| Link | Means | Target |
|---|---|---|
| `rests-on` | holds only if the target does | any |
| `answers` | answers the question | question |
| `for` | is an option for | question, issue, risk, requirement, need |
| `supersedes` | replaces the target, which stays as history | any |
| `conflicts` | can't both hold | any |
| `resolves` | settles the target | question, issue, risk, assumption, task |
| `satisfies` | meets it | requirement, need, decision |
| `derives-from` | a requirement, from what it serves | need, requirement |
| `part-of` | a piece of a larger card, due when it is due | any |
| `due` | to be settled before the milestone | milestone |
| `after` | comes after: milestones and tasks in order | any |
| `see` | related | any |
| `merged-into`, `split-from` | traces of refactoring | any |

## 5. The store

```
$CARDS_HOME (default $XDG_DATA_HOME/cards, or ~/.local/share/cards)
  mappings.json          which folders belong to which deck
  decks/<key>/
    deck.json            key, title, created
    events.jsonl         one event per line, append-only
    .gitattributes       events.jsonl merge=union
    .gitignore           the lock file
```

- **A deck is a log of events** (`event/1`): `add`, `mark`, `edit`, `note`, `link`, `unlink`.
  Each names its card and carries `at` (UTC) and `by` (the agent and session, or `person`). The
  cards are derived by replaying the events in time order; nothing is stored twice and nothing
  is rewritten, so the history of every card is kept without git.
- **Every event is validated** when written, and again when read. Written, a link to a card that
  doesn't exist, or of the wrong kind, is refused with a message an agent can act on.
- **Every write is under a lock** on the deck's folder, so sessions writing at once neither lose
  an event nor give two cards one id.
- **A deck can be a git repository.** Union merge keeps both sides' events; replaying by time puts
  them in order. What a merge can leave behind (a link to a card the other clone hasn't added, two
  cards with one id) is kept, and reported by `check`.
- **No secrets and no personal data.** A deck is plain text and may be shared.

## 6. Commands

```sh
# Recording: agents and people
cards add <kind> '<text>' [--status s] [--note t]... [--source t]... [--evidence t]...
          [--date d] [--checked d] [--accept t] [--link <rel>:<id>]...
cards mark <id> <status> ['<why>']           # a reason, unless the card is settled or done
cards edit <id> [--text t] [--date d] [--checked d] [--accept t] [--why t]
cards note <id> ['<note>'] [--source t]... [--evidence t]...
cards link|unlink <id> <rel> <target>...

# Reading
cards status                                 # the deck at a glance, and what each view finds
cards list [--kind k]... [--status s]... [--all] [--since d] [-v]
cards show <id>...                           # in full, with the cards that link to it
cards history <id>                           # its events, and what it replaced or was replaced by
cards next                                   # unresolved, by the milestone due before
cards shaky [--days n]                       # in force, resting on something unsettled
cards requirements                           # to decide, conflicts, gaps, test sources
cards check                                  # the deck's own problems, and cards to triage
cards html [<file> | -]                      # the deck as one page to browse in a browser

# Configuring: the developer's
cards deck add <key> --title '<title>' | update <key> --title | list | map <key> [<path>] | unmap
cards skills install [--agent a]... [--project [p]] [--copy] [--dir d] | show
```

- **The deck** is `--deck` (`-d`), then `$CARDS_DECK`, then the nearest mapped folder. If none
  applies, cards refuses and lists the decks; it never guesses. Creating and mapping decks is the
  developer's, as in paper.
- **Ids** are given as `c-7f3a`, `7f3a` or `<deck>#c-7f3a`.
- **`html`** writes one self-contained page (`page.html` with the deck's data embedded as JSON)
  to a file the developer names, outside the store: a browser installed as a snap can't open
  hidden folders. It needs no server; its script builds the page from text nodes only, so nothing
  a card says is read as markup. Without a file it refuses at a terminal, and `-` prints it.
- **Every reading view** prints text, `--format markdown`, or `--json`. Text is wrapped to the
  terminal. Markdown is one document a person reads, renders or pastes anywhere. JSON is what an
  agent reads; it holds what the text shows, as data.
- **Views apply to the kinds they read.** `next` reads milestones and `due`, `shaky` decisions,
  chosen options and accepted requirements, `requirements` requirements and needs. A deck holds
  every kind at once, and `status` reports only the views that apply.
- **`shaky`** follows `rests-on` through every step. Weak ground is an unverified assumption, a
  fact that is stale, wrong or checked more than `--days` (30) ago, a provisional decision, or
  anything not settled. It also lists open issues and risks that nothing resolves and no milestone
  is due for.
- **`check`** finds: links to missing cards, a card added twice, a superseded card nothing
  supersedes, a settled card superseding one still in force, an answered question nothing
  answers, an open question that a card answers or an option settles, a fact never checked. **To
  triage** lists unresolved cards linked to nothing: captured, not yet placed.
- **`requirements`** lists proposed requirements to decide, conflicts between live ones (and the
  decision addressing each), accepted ones with no acceptance criterion, live ones traced to no
  need, needs that no live requirement serves, and the test sources: accepted, with a criterion.

## 7. The skill

cards ships a knowledge skill (`src/cards/skill/SKILL.md`), installed with `cards skills
install` as paper's is. It tells a session how to read a deck at the start, how to capture and
refine cards, how to write one, when to split, merge or supersede, how to ingest a document, and
how to answer from a deck. Most of the value is there: the code fixes only what must be fixed.

## 8. Tests and requirements

A test written from a requirement carries the requirement's text in its docstring and a line
naming its card, `cards: <deck>#<id>`. Which requirements have tests is then a search of the
project, which an agent does; cards never reads a project.

## 9. Decisions

1. **An event log, not markdown files.** Agents read and write JSON; rendering a selection of cards
   as one document is simpler than stitching files together. Recording through commands means
   every write is validated.
2. **One deck, every kind.** All of a project's planning in one place; views choose what to read.
3. **Random ids.** Clones of a shared deck never collide; a card's text says what it is, so links
   don't need readable ids.
4. **Statuses per kind, classes for the views.** A status says what happened to the card in its
   own terms (answered, confirmed, superseded); the class is what the views reason with.
5. **Recording and configuring are separate,** as in paper: agents record; the developer creates
   and maps decks.
6. **No connectors.** Moving information from documents, notes, GitHub or paper into a deck is an
   agent's translation, guided by the skill.
7. **Personal first.** Sharing is a git repository of a deck. Teams wait until there is a need.
8. **Standard library, plain files, no services;** under about 3,000 lines of code.
9. **No labels or categories.** Which part of an application a card concerns is decided by the
   reader, from its content, when reading: components change over time and stored labels drift.
   Adding an optional field later is additive to the event log; removing one is not.
