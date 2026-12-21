"""The views of a deck, as data (docs/design.md §6). Each returns plain dicts and lists, which
`render` writes as text or markdown and `--json` prints as they are.

A view applies to the kinds of card it reads: `next` needs milestones, `shaky` decisions or
requirements, `requirements` requirements. A deck can hold every kind at once.
"""

from datetime import date, timedelta
from typing import Any

from .model import CLOSED, KINDS, OPEN, PARKED, SETTLED, Card, Deck

# The order kinds are shown in: what needs settling first, what is known last.
ORDER = (
    'question',
    'assumption',
    'issue',
    'risk',
    'decision',
    'option',
    'requirement',
    'task',
    'need',
    'fact',
    'milestone',
)
STALE_DAYS = 30  # a fact checked longer ago than this is shaky ground


def by_kind(cards: list[Card]) -> list[Card]:
    return sorted(cards, key=lambda c: (ORDER.index(c.kind), c.added, c.id))


def summary(card: Card) -> dict[str, Any]:
    data = {'id': card.id, 'kind': card.kind, 'status': card.status, 'text': card.text}
    if card.why:
        data['why'] = card.why
    return data


def select(
    deck: Deck, kinds: list[str] | None, statuses: list[str] | None, every: bool
) -> list[Card]:
    """Cards of the given kinds and statuses; by default the unresolved ones."""
    found = []
    for card in deck.cards.values():
        if kinds and card.kind not in kinds:
            continue
        if statuses:
            if card.status not in statuses:
                continue
        elif not every and not card.unresolved:
            continue
        found.append(card)
    return by_kind(found)


def show(deck: Deck, card: Card) -> dict[str, Any]:
    data = card.as_dict()
    data['links'] = [
        {
            'rel': rel,
            **(summary(deck.cards[to]) if to in deck.cards else {'id': to, 'missing': True}),
        }
        for rel, to in card.links
    ]
    data['linked from'] = [{'rel': rel, **summary(c)} for rel, c in deck.incoming(card.id)]
    return data


def history(deck: Deck, card: Card) -> dict[str, Any]:
    """The card's events, and the chain of cards it replaced and that replaced it."""
    before, seen = [], {card.id}
    current = card
    while replaced := [
        t for t in current.targets('supersedes') if t in deck.cards and t not in seen
    ]:
        current = deck.cards[replaced[0]]
        seen.add(current.id)
        before.append(current)
    after, current = [], card
    while replacing := [
        c for rel, c in deck.incoming(current.id) if rel == 'supersedes' and c.id not in seen
    ]:
        current = replacing[0]
        seen.add(current.id)
        after.append(current)
    events = []
    for event in card.events:
        item = {k: v for k, v in event.items() if k not in ('schema', 'card', 'by')}
        item['by'] = event.get('by', {}).get('agent')
        events.append(item)
    return {
        'card': summary(card),
        'replaced': [summary(c) | {'date': c.date} for c in before],
        'replaced by': [summary(c) | {'date': c.date} for c in after],
        'events': events,
    }


# --- next: what stands before each milestone ---------------------------------------------------


def _milestones(deck: Deck) -> list[Card]:
    """Milestones in order: each after the ones it names with `after`, else as added."""
    pending = [c for c in by_kind(list(deck.cards.values())) if c.kind == 'milestone']
    pending.sort(key=lambda c: (c.added, c.id))
    ordered: list[Card] = []
    while pending:
        ready = [
            c for c in pending if not any(t in {p.id for p in pending} for t in c.targets('after'))
        ]
        step = ready[0] if ready else pending[0]  # a cycle: take the earliest
        ordered.append(step)
        pending.remove(step)
    return ordered


def due(deck: Deck, card: Card) -> str | None:
    """The milestone a card is due before: its own, or the nearest one through `part-of`."""
    seen = set()
    while card.id not in seen:
        seen.add(card.id)
        if targets := [t for t in card.targets('due') if t in deck.cards]:
            return targets[0]
        parents = [t for t in card.targets('part-of') if t in deck.cards]
        if not parents:
            return None
        card = deck.cards[parents[0]]
    return None


def next_view(deck: Deck) -> dict[str, Any]:
    groups: dict[str | None, list[Card]] = {}
    for card in deck.cards.values():
        if card.kind != 'milestone' and card.unresolved:
            groups.setdefault(due(deck, card), []).append(card)
    milestones = []
    for milestone in _milestones(deck):
        if milestone.cls == CLOSED and milestone.id not in groups:
            continue
        cards = by_kind(groups.pop(milestone.id, []))
        milestones.append({**summary(milestone), 'cards': [summary(c) for c in cards]})
    return {
        'milestones': milestones,
        'no milestone': [summary(c) for c in by_kind(groups.pop(None, []))],
    }


# --- shaky: what holds only if something unsettled does ----------------------------------------


def weakness(card: Card, today: date, stale_days: int) -> str | None:
    """Why a card is weak ground to rest on, or None."""
    if card.kind == 'fact':
        if card.status != 'current':
            return f'fact, {card.status}'
        if not card.checked:
            return 'fact, never checked'
        age = (today - date.fromisoformat(card.checked)).days
        return f'fact, checked {age} days ago' if age > stale_days else None
    if card.status == 'provisional':
        return 'provisional'
    if card.cls == SETTLED:
        return None
    return f'{card.kind}, {card.status}'


def shaky(deck: Deck, today: date | None = None, stale_days: int = STALE_DAYS) -> dict[str, Any]:
    today = today or date.today()
    found = []
    for card in by_kind(list(deck.cards.values())):
        if card.kind not in ('decision', 'requirement', 'option') or card.cls != SETTLED:
            continue
        grounds: dict[str, dict[str, Any]] = {}
        stack, seen = [(t, 1) for t in card.targets('rests-on')], {card.id}
        while stack:
            target, depth = stack.pop()
            if target in seen:
                continue
            seen.add(target)
            ground = deck.cards.get(target)
            if ground is None:
                grounds[target] = {'id': target, 'why': 'missing', 'depth': depth}
                continue
            if why := weakness(ground, today, stale_days):
                grounds[target] = {**summary(ground), 'weak': why, 'depth': depth}
            stack.extend((t, depth + 1) for t in ground.targets('rests-on'))
        conflicts = [
            summary(other)
            for other in [deck.cards.get(t) for t in card.targets('conflicts')]
            + [c for rel, c in deck.incoming(card.id) if rel == 'conflicts']
            if other is not None and other.cls == SETTLED
        ]
        if grounds or conflicts:
            found.append(
                {
                    **summary(card),
                    'rests on': sorted(grounds.values(), key=lambda g: g['depth']),
                    'conflicts': conflicts,
                }
            )
    unowned = [
        summary(card)
        for card in by_kind(list(deck.cards.values()))
        if card.kind in ('issue', 'risk')
        and card.cls == OPEN
        and not due(deck, card)
        and not any(rel in ('resolves', 'for') for rel, _ in deck.incoming(card.id))
    ]
    return {'shaky': found, 'nothing resolving': unowned, 'stale after days': stale_days}


# --- requirements ------------------------------------------------------------------------------


def requirements(deck: Deck) -> dict[str, Any]:
    reqs = [c for c in by_kind(list(deck.cards.values())) if c.kind == 'requirement']
    live = [c for c in reqs if c.cls in (OPEN, SETTLED)]
    conflicts, seen = [], set()
    for card in live:
        for target in card.targets('conflicts'):
            other = deck.cards.get(target)
            if other and other.cls in (OPEN, SETTLED) and (card.id, target) not in seen:
                seen.add((target, card.id))
                settled_by = [
                    summary(c)
                    for c in deck.cards.values()
                    if c.kind == 'decision'
                    and {card.id, target} & set(c.targets('supersedes', 'satisfies', 'resolves'))
                ]
                conflicts.append(
                    {'a': summary(card), 'b': summary(other), 'addressed by': settled_by}
                )
    needs = [c for c in deck.cards.values() if c.kind == 'need' and c.cls == SETTLED]
    served = {t for c in live for t in c.targets('derives-from')}
    return {
        'to decide': [summary(c) for c in reqs if c.status == 'proposed'],
        'conflicts': conflicts,
        'no acceptance criterion': [summary(c) for c in reqs if c.cls == SETTLED and not c.accept],
        'traced to no need': [summary(c) for c in live if not c.targets('derives-from')],
        'needs nothing serves': [summary(c) for c in by_kind(needs) if c.id not in served],
        'test sources': [
            summary(c) | {'accept': c.accept} for c in reqs if c.cls == SETTLED and c.accept
        ],
    }


# --- check: what the deck itself gets wrong ----------------------------------------------------


def check(deck: Deck) -> dict[str, Any]:
    found: list[str] = list(deck.problems)
    for card in deck.cards.values():
        for rel, to in card.links:
            target = deck.cards.get(to)
            if target is None:
                found.append(f'{card.id} {rel} {to}: no such card')
            elif card.kind != 'milestone' and rel == 'due' and target.kind != 'milestone':
                found.append(f'{card.id} is due before {to}, which is a {target.kind}')
    replaced = {to for c in deck.cards.values() for to in c.targets('supersedes')}
    for card in deck.cards.values():
        if card.status == 'superseded' and card.id not in replaced:
            found.append(f'{card.id} is superseded, but nothing supersedes it')
        for to in card.targets('supersedes'):
            target = deck.cards.get(to)
            if target and target.cls != CLOSED and card.cls in (SETTLED, CLOSED):
                found.append(f'{card.id} supersedes {to}, which is still {target.status}')
        if card.kind == 'question' and card.status == 'answered':
            if not any(rel in ('answers', 'resolves') for rel, _ in deck.incoming(card.id)):
                found.append(f'{card.id} is answered, but no card answers it')
        if card.kind == 'question' and card.unresolved:
            answering = [
                c.id
                for rel, c in deck.incoming(card.id)
                if rel == 'answers' and c.cls in (SETTLED, CLOSED) and c.status != 'superseded'
            ]
            chosen = [
                c.id for rel, c in deck.incoming(card.id) if rel == 'for' and c.status == 'chosen'
            ]
            if answering or chosen:
                found.append(
                    f'{card.id} is still {card.status}, but {", ".join(answering + chosen)} settles it'
                )
        if card.kind == 'fact' and card.status == 'current' and not card.checked:
            found.append(f'{card.id} is a fact with no date it was checked')
    triage = [
        summary(card)
        for card in by_kind(list(deck.cards.values()))
        if card.cls in (OPEN, PARKED) and not card.links and not deck.incoming(card.id)
    ]
    return {'problems': found, 'to triage': triage}


# --- status: the deck at a glance ---------------------------------------------------------------


def status(deck: Deck, title: str) -> dict[str, Any]:
    counts = []
    for kind in ORDER:
        cards = [c for c in deck.cards.values() if c.kind == kind]
        if cards:
            row = {'kind': kind, 'total': len(cards)}
            for name in KINDS[kind]:
                if n := sum(c.status == name for c in cards):
                    row[name] = n
            counts.append(row)
    checked, unsure = check(deck), shaky(deck)
    views = {
        'check': len(checked['problems']),
        'to triage': len(checked['to triage']),
        'shaky': len(unsure['shaky']),
        'nothing resolving': len(unsure['nothing resolving']),
    }
    if any(c.kind == 'milestone' for c in deck.cards.values()):
        views['next'] = sum(len(m['cards']) for m in next_view(deck)['milestones'])
    if any(c.kind == 'requirement' for c in deck.cards.values()):
        views['requirements to decide'] = len(requirements(deck)['to decide'])
    return {
        'deck': deck.key,
        'title': title,
        'cards': len(deck.cards),
        'kinds': counts,
        'views': views,
    }


def recent(deck: Deck, since: str) -> list[dict[str, Any]]:
    """Cards added or changed since a date: what changed this week."""
    cards = [c for c in deck.cards.values() if c.changed[:10] >= since]
    return [summary(c) | {'changed': c.changed} for c in sorted(cards, key=lambda c: c.changed)]


def since_date(given: str) -> str:
    if given == 'today':
        return date.today().isoformat()
    if given.endswith('d') and given[:-1].isdigit():
        return (date.today() - timedelta(days=int(given[:-1]))).isoformat()
    date.fromisoformat(given)
    return given
