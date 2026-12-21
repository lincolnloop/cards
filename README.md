# cards

Planning as cards. A deck holds everything a piece of work has to get right before it can be
done: the questions, facts, assumptions, decisions, options, issues, risks, tasks, milestones,
needs and requirements, each with a status, linked to what it rests on, answers or replaces.
Agents and people record cards from the command line; views show what is unresolved before each
milestone, what is in force on unsettled ground, which requirements conflict or can't be tested,
and what the deck itself gets wrong.

paper records what happened. cards holds what still has to be decided, and why.

## Install

```sh
uv tool install /path/to/cards      # or a git URL
cards skills install --agent claude-code
cards deck add cutover --title 'The cutover'
cards deck map cutover ~/work/app   # cards run in that folder use the deck
```

The store is `$CARDS_HOME`, by default `~/.local/share/cards`. A deck's folder can be a git
repository, to keep or share it; its events merge with `merge=union`.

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
