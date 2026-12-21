# cards

Planning as cards. A deck holds everything a piece of work has to get right before it can be
done: the questions, facts, assumptions, decisions, options, issues, risks, tasks, milestones,
needs and requirements, each with a status, linked to what it rests on, answers or replaces.
Agents and people record cards from the command line; views show what is unresolved before each
milestone, what is in force on unsettled ground, which requirements conflict or can't be tested,
and what the deck itself gets wrong.

paper records what happened. cards holds what still has to be decided, and why.

## Install

cards is installed with [uv](https://docs.astral.sh/uv/) from its git repository:

```sh
uv tool install git+https://github.com/lincolnloop/cards   # puts `cards` on the PATH
uv tool upgrade cards                                      # later, to upgrade
```

Then install the skill that tells your agent how to use cards, and start a deck:

```sh
cards skills install --agent claude-code   # links ~/.agents/skills/cards for Claude Code
cards skills install --project ~/work/app  # or into one project only
cards deck add cutover --title 'The cutover'
cards deck map cutover ~/work/app          # cards run in that folder use the deck
```

`cards skills install --help` lists the agents it knows. Run it again after upgrading cards to
update the skill.

The store is `$CARDS_HOME`, by default `~/.local/share/cards` (or `$XDG_DATA_HOME/cards`).
Nothing is added to the projects you work on, unless you install the skill into one.

## Working as a team

A deck is a folder in the store, `decks/<key>/`, and that folder can be a git repository shared
by the team. One person runs `cards deck add`, then `git init` in the deck's folder and pushes it
to a repository the team can reach; everyone else clones it into `$CARDS_HOME/decks/<key>` and runs
`cards deck map <key>` in their checkout of the project. After that it is ordinary git: pull
before reading, commit and push after recording. It works because nothing is ever rewritten. A
deck is an append-only log, `events.jsonl`, with one event per line for every card added, marked,
edited, noted or linked; the cards are derived by replaying it, and each event records when it was
written and by whom (a person, or which agent and session). The deck's `.gitattributes` merges
the log with `merge=union`, so two people's new events are both kept and git never reports a
conflict. Card identifiers are random (`c-7f3a`), not sequential, so cards added in two clones
at the same time don't compete for the next number. The lock file is kept out of git by the
deck's own `.gitignore`. A deck is plain text: keep secrets and personal data out of it, and keep
a client's deck in a repository only the people on that work can see.

## Use

```sh
cards add question 'Do review apps create their own queues?'
cards add assumption 'Both branches run the same Celery version.' --link due:c-m1r5
cards add decision 'No new queues during the migration.' --status provisional \
  --link rests-on:c-4kx2 --note 'Each producer moves on its own and can move back.'
cards mark c-4kx2 confirmed

cards status          # the deck at a glance
cards next            # unresolved, by milestone
cards shaky           # decisions on unsettled ground
cards requirements    # to decide, conflicts, gaps, test sources
cards check           # the deck's own problems, and cards to triage
cards list --kind question --format markdown > questions.md
```

Every view takes `--json`. See [docs/design.md](docs/design.md) for the model and the commands,
and [docs/roadmap.md](docs/roadmap.md) for what's next.
