"""`cards html`: the deck as one self-contained page to browse in a browser (docs/design.md §6).

The page is `page.html` with the deck's data embedded as JSON. Its script builds everything from
that data with text nodes only, so nothing a card says is ever read as markup. It needs no
server and no network: the file can be opened from disk, kept, or mailed to someone.
"""

import json
from importlib.resources import files
from typing import Any

from . import views
from .model import Deck

PLACEHOLDER = '/*CARDS-DATA*/null'


def data(deck: Deck, title: str) -> dict[str, Any]:
    """Every card, with what the views say about it, and the views themselves."""
    cards = []
    for card in views.by_kind(list(deck.cards.values())):
        item = card.as_dict()
        for name in ('notes', 'sources', 'evidence', 'links'):
            item.setdefault(name, [])
        item['due'] = views.due(deck, card) if card.kind != 'milestone' else None
        item['linked from'] = [[rel, c.id] for rel, c in deck.incoming(card.id)]
        cards.append(item)
    unsure = views.shaky(deck)
    checked = views.check(deck)
    upcoming = views.next_view(deck)
    return {
        'deck': deck.key,
        'title': title,
        'status': views.status(deck, title),
        'cards': cards,
        'order': list(views.ORDER),
        'next': {
            'milestones': [
                {'id': m['id'], 'cards': [c['id'] for c in m['cards']]}
                for m in upcoming['milestones']
            ],
            'no milestone': [c['id'] for c in upcoming['no milestone']],
        },
        'shaky': [
            {
                'id': s['id'],
                'rests on': [
                    {'id': g['id'], 'weak': g.get('weak') or g.get('why')} for g in s['rests on']
                ],
                'conflicts': [c['id'] for c in s['conflicts']],
            }
            for s in unsure['shaky']
        ],
        'nothing resolving': [c['id'] for c in unsure['nothing resolving']],
        'problems': checked['problems'],
        'to triage': [c['id'] for c in checked['to triage']],
    }


def render(page_data: dict[str, Any]) -> str:
    template = (files('cards') / 'page.html').read_text(encoding='utf-8')
    # `</` can't appear inside a script element, and U+2028/9 break older parsers.
    embedded = (
        json.dumps(page_data, ensure_ascii=False)
        .replace('</', '<\\/')
        .replace('\u2028', '\\u2028')
        .replace('\u2029', '\\u2029')
    )
    title = page_data['title'].replace('&', '&amp;').replace('<', '&lt;')
    return template.replace(PLACEHOLDER, embedded).replace(
        '<title>cards</title>', f'<title>{title}</title>'
    )
