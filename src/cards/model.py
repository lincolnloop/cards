"""Cards, their kinds, statuses and links, and how a deck's state is derived from its events
(docs/design.md §4, §5).

A deck is a log of events. Nothing in it is rewritten: a card's current text, status and links
are the result of replaying its events in order. Every event is validated before it is written,
and every event read is validated again, so a deck merged from two clones is checked as well.
"""

import re
from dataclasses import dataclass, field
from datetime import date
from typing import Any

SCHEMA = 'event/1'

# Each status of each kind falls in one of four classes, which the views read:
#   open     needs something done or settled      parked   deferred on purpose
#   settled  in force: decided, accepted, known   closed   finished, replaced or discarded
OPEN, PARKED, SETTLED, CLOSED = 'open', 'parked', 'settled', 'closed'

# kind: {status: class}; the first status is a new card's default.
KINDS: dict[str, dict[str, str]] = {
    'question': {'open': OPEN, 'answered': CLOSED, 'deferred': PARKED, 'dropped': CLOSED},
    'fact': {'current': SETTLED, 'stale': OPEN, 'wrong': CLOSED, 'dropped': CLOSED},
    'assumption': {
        'unverified': OPEN,
        'confirmed': SETTLED,
        'wrong': CLOSED,
        'dropped': CLOSED,
    },
    'decision': {
        'proposed': OPEN,
        'provisional': SETTLED,
        'decided': SETTLED,
        'superseded': CLOSED,
        'deferred': PARKED,
        'dropped': CLOSED,
    },
    'option': {
        'proposed': OPEN,
        'chosen': SETTLED,
        'rejected': CLOSED,
        'deferred': PARKED,
        'dropped': CLOSED,
    },
    'task': {
        'open': OPEN,
        'blocked': OPEN,
        'done': CLOSED,
        'deferred': PARKED,
        'dropped': CLOSED,
    },
    'issue': {'open': OPEN, 'resolved': CLOSED, 'deferred': PARKED, 'dropped': CLOSED},
    'risk': {
        'open': OPEN,
        'mitigated': CLOSED,
        'accepted': SETTLED,
        'deferred': PARKED,
        'dropped': CLOSED,
    },
    'milestone': {'planned': SETTLED, 'reached': CLOSED, 'dropped': CLOSED},
    'need': {'current': SETTLED, 'met': CLOSED, 'dropped': CLOSED},
    'requirement': {
        'proposed': OPEN,
        'accepted': SETTLED,
        'rejected': CLOSED,
        'superseded': CLOSED,
        'deferred': PARKED,
        'dropped': CLOSED,
    },
}

# Moving to one of these needs no reason; any other change of status does.
NO_REASON = {
    'answered',
    'confirmed',
    'decided',
    'chosen',
    'done',
    'resolved',
    'mitigated',
    'reached',
    'accepted',
    'met',
    'current',
}

# Links, read as "card <rel> target". A rel limited to some kinds of target names them.
RELS: dict[str, tuple[str, ...] | None] = {
    'rests-on': None,  # holds only if the target does
    'answers': ('question',),
    'for': ('question', 'issue', 'risk', 'requirement', 'need'),  # an option for
    'supersedes': None,  # replaces the target, which stays as history
    'conflicts': None,  # can't both hold
    'resolves': ('question', 'issue', 'risk', 'assumption', 'task'),  # settles the target
    'satisfies': ('requirement', 'need', 'decision'),  # meets it
    'derives-from': ('need', 'requirement'),  # a requirement, from what it serves
    'part-of': None,  # a piece of a larger card, due when it is due
    'due': ('milestone',),  # to be settled before the milestone
    'after': None,  # comes after the target: milestones and tasks in order
    'see': None,  # related
    'merged-into': None,  # a duplicate, kept as a trace
    'split-from': None,  # one of the cards the target was split into
}

ID = re.compile(r'c-[0-9a-z]{4}')
DATE = re.compile(r'\d{4}-\d{2}-\d{2}')
FIELDS = ('text', 'date', 'checked', 'accept')  # a card's own values, set by add and edit
LISTS = ('notes', 'sources', 'evidence')  # appended by add and note, never removed
OPS = ('add', 'mark', 'edit', 'note', 'link', 'unlink')


class Invalid(Exception):
    pass


def default_status(kind: str) -> str:
    return next(iter(KINDS[kind]))


def status_class(kind: str, status: str) -> str:
    return KINDS[kind][status]


def check_kind(kind: str) -> None:
    if kind not in KINDS:
        raise Invalid(f'unknown kind {kind!r}: one of {", ".join(KINDS)}')


def check_status(kind: str, status: str) -> None:
    if status not in KINDS[kind]:
        raise Invalid(f'a {kind} is never {status!r}: one of {", ".join(KINDS[kind])}')


def check_rel(rel: str) -> None:
    if rel not in RELS:
        raise Invalid(f'unknown link {rel!r}: one of {", ".join(RELS)}')


def check_date(value: str, name: str) -> None:
    if not DATE.fullmatch(value):
        raise Invalid(f'{name} must be a date, YYYY-MM-DD: {value!r}')
    try:
        date.fromisoformat(value)
    except ValueError as exc:
        raise Invalid(f'{name} is not a real date: {value!r}') from exc


def _text(event: dict[str, Any], name: str, required: bool = True) -> None:
    value = event.get(name)
    if value is None and not required:
        return
    if not isinstance(value, str) or not value.strip():
        raise Invalid(f'{event.get("op")} needs {name}, as text')


def validate(event: dict[str, Any]) -> None:
    """Refuse an event that isn't well formed, saying why. Links to cards that don't exist are
    the deck's concern (`Deck.apply`), not the event's."""
    if event.get('schema') != SCHEMA:
        raise Invalid(f'schema must be {SCHEMA}')
    op = event.get('op')
    if op not in OPS:
        raise Invalid(f'unknown op {op!r}: one of {", ".join(OPS)}')
    if not isinstance(event.get('card'), str) or not ID.fullmatch(event['card']):
        raise Invalid(f'card must be an id like c-7f3a: {event.get("card")!r}')
    _text(event, 'at')
    if op == 'add':
        check_kind(event.get('kind', ''))
        check_status(event['kind'], event.get('status', ''))
        _text(event, 'text')
    if op in ('add', 'edit'):
        for name in ('date', 'checked'):
            if event.get(name) is not None:
                check_date(event[name], name)
        _text(event, 'accept', required=False)
    if op == 'edit':
        if not any(event.get(name) is not None for name in FIELDS):
            raise Invalid('edit changes nothing: give the text, a date, checked or accept')
        _text(event, 'text', required=False)
    if op == 'mark':
        _text(event, 'status')
        _text(event, 'why', required=False)
    if op in ('add', 'note'):
        for name in LISTS:
            values = event.get(name, [])
            if not isinstance(values, list) or not all(isinstance(v, str) and v for v in values):
                raise Invalid(f'{name} must be a list of text')
        if op == 'note' and not any(event.get(name) for name in LISTS):
            raise Invalid('note adds nothing: give a note, a source or evidence')
    links = event.get('links', []) if op == 'add' else [event] if op in ('link', 'unlink') else []
    for link in links:
        check_rel(link.get('rel', ''))
        if not isinstance(link.get('to'), str) or not ID.fullmatch(link['to']):
            raise Invalid(f'a link must name a card id like c-7f3a: {link.get("to")!r}')


@dataclass
class Card:
    id: str
    kind: str
    status: str
    text: str
    added: str
    changed: str
    by: dict[str, Any]
    date: str | None = None
    checked: str | None = None
    accept: str | None = None
    why: str | None = None  # the reason given with the last change of status
    notes: list[str] = field(default_factory=list)
    sources: list[str] = field(default_factory=list)
    evidence: list[str] = field(default_factory=list)
    links: list[tuple[str, str]] = field(default_factory=list)  # (rel, target)
    events: list[dict[str, Any]] = field(default_factory=list)

    @property
    def cls(self) -> str:
        return status_class(self.kind, self.status)

    @property
    def unresolved(self) -> bool:
        return self.cls in (OPEN, PARKED)

    def targets(self, *rels: str) -> list[str]:
        return [to for rel, to in self.links if rel in rels]

    def as_dict(self) -> dict[str, Any]:
        data = {
            'id': self.id,
            'kind': self.kind,
            'status': self.status,
            'class': self.cls,
            'text': self.text,
        }
        for name in ('date', 'checked', 'accept', 'why'):
            if getattr(self, name):
                data[name] = getattr(self, name)
        for name in LISTS:
            if getattr(self, name):
                data[name] = getattr(self, name)
        if self.links:
            data['links'] = [{'rel': rel, 'to': to} for rel, to in self.links]
        data.update({'added': self.added, 'changed': self.changed, 'by': self.by})
        return data


class Deck:
    """A deck's cards, derived from its events in the order they happened."""

    def __init__(self, key: str, events: list[dict[str, Any]]) -> None:
        self.key = key
        self.cards: dict[str, Card] = {}
        self.problems: list[str] = []  # what a merge of two clones can leave behind
        order = sorted(range(len(events)), key=lambda n: (events[n].get('at', ''), n))
        for n in order:
            self.apply(events[n], strict=False)

    def apply(self, event: dict[str, Any], strict: bool = True) -> None:
        """Apply one event. Strict (when writing), a reference to a card that doesn't exist is
        refused; read from the log, it is kept and reported, since a clone may add it later."""
        validate(event)
        op, card_id = event['op'], event['card']
        card = self.cards.get(card_id)
        if op == 'add':
            if card is not None:
                self._problem(strict, f'{card_id} is added twice: two clones chose the same id')
                return
            card = Card(
                id=card_id,
                kind=event['kind'],
                status=event['status'],
                text=event['text'],
                added=event['at'],
                changed=event['at'],
                by=event.get('by', {}),
            )
            for name in ('date', 'checked', 'accept'):
                setattr(card, name, event.get(name))
            self.cards[card_id] = card
        elif card is None:
            self._problem(strict, f'{op} on {card_id}, which no event adds')
            return
        if op == 'mark':
            if event['status'] not in KINDS[card.kind]:
                raise Invalid(f'a {card.kind} is never {event["status"]!r}')
            card.status, card.why = event['status'], event.get('why')
        elif op == 'edit':
            for name in FIELDS:
                if event.get(name) is not None:
                    setattr(card, name, event[name])
        if op in ('add', 'note'):
            for name in LISTS:
                getattr(card, name).extend(event.get(name, []))
        links = event.get('links', []) if op == 'add' else [event] if op == 'link' else []
        for link in links:
            self._link(card, link['rel'], link['to'], strict)
        if op == 'unlink' and (event['rel'], event['to']) in card.links:
            card.links.remove((event['rel'], event['to']))
        card.changed = event['at']
        card.events.append(event)

    def _link(self, card: Card, rel: str, to: str, strict: bool) -> None:
        target = self.cards.get(to)
        if target is None:
            if strict:
                raise Invalid(f'{card.id} {rel} {to}: no card {to} in deck {self.key}')
        elif strict and RELS[rel] and target.kind not in RELS[rel]:
            raise Invalid(
                f'{card.id} {rel} {to}: {rel} links to a {" or ".join(RELS[rel])}, '
                f'and {to} is a {target.kind}'
            )
        if to == card.id:
            raise Invalid(f"{card.id} can't link to itself")
        if (rel, to) not in card.links:
            card.links.append((rel, to))

    def _problem(self, strict: bool, message: str) -> None:
        if strict:
            raise Invalid(message)
        self.problems.append(message)

    def find(self, given: str) -> Card:
        """A card by id, with or without its `c-` prefix or the deck's `<key>#`."""
        given = given.split('#', 1)[1] if '#' in given else given
        given = given if given.startswith('c-') else f'c-{given}'
        if given not in self.cards:
            raise Invalid(f'no card {given} in deck {self.key}')
        return self.cards[given]

    def incoming(self, card_id: str) -> list[tuple[str, Card]]:
        return [(rel, c) for c in self.cards.values() for rel, to in c.links if to == card_id]
