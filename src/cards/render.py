"""Views written for people: plain text for the terminal, or markdown (docs/design.md §6).

Both forms have the same structure: a title, then a heading per group, then one item per card
with its id, kind and status, and its text. Text is wrapped to the terminal; markdown is not.
"""

import shutil
import sys
import textwrap
from typing import Any


class Writer:
    def __init__(self, markdown: bool) -> None:
        self.markdown = markdown
        self.lines: list[str] = []
        tty = sys.stdout.isatty()
        self.width = shutil.get_terminal_size((100, 24)).columns if tty else 100

    def title(self, text: str) -> None:
        if self.markdown:
            self.lines += [f'# {text}', '']
        else:
            self.lines += [text, '=' * min(len(text), self.width), '']

    def heading(self, text: str) -> None:
        if self.lines and self.lines[-1] != '':
            self.lines.append('')
        self.lines += [f'## {text}', ''] if self.markdown else [f'  {text}', '']

    def para(self, text: str, indent: int = 1) -> None:
        if self.markdown:
            self.lines.append(text)
        else:
            pad = '  ' * indent
            self.lines += textwrap.wrap(
                text, self.width, initial_indent=pad, subsequent_indent=pad, break_long_words=False
            )

    def item(self, head: str, text: str, details: list[str] | None = None, level: int = 0) -> None:
        details = details or []
        if self.markdown:
            pad = '  ' * level
            self.lines.append(f'{pad}- {head} {text}'.rstrip())
            self.lines += [f'{pad}  - {d}' for d in details]
            return
        pad = '    ' + '  ' * level
        first = f'{pad}{head}  '
        self.lines += textwrap.wrap(
            text,
            self.width,
            initial_indent=first,
            subsequent_indent=' ' * len(first),
            break_long_words=False,
        ) or [first.rstrip()]
        for detail in details:
            self.lines += textwrap.wrap(
                detail,
                self.width,
                initial_indent=' ' * len(first) + '- ',
                subsequent_indent=' ' * (len(first) + 2),
                break_long_words=False,
            )

    def blank(self) -> None:
        if self.lines and self.lines[-1] != '':
            self.lines.append('')

    def text(self) -> str:
        while self.lines and self.lines[-1] == '':
            self.lines.pop()
        return '\n'.join(self.lines) + '\n'


def head(card: dict[str, Any], markdown: bool, kind: bool = True) -> str:
    label = f'{card["kind"]}, {card["status"]}' if kind else card['status']
    return f'**{card["id"]}** ({label})' if markdown else f'{card["id"]}  {label:<20}'.rstrip()


def cards(w: Writer, items: list[dict[str, Any]], verbose: bool = False, level: int = 0) -> None:
    for card in items:
        details = []
        if card.get('why'):
            details.append(f'Why: {card["why"]}')
        if verbose:
            details += card.get('notes', [])
            details += [f'Source: {s}' for s in card.get('sources', [])]
            details += [f'Evidence: {e}' for e in card.get('evidence', [])]
            if card.get('accept'):
                details.append(f'Accept: {card["accept"]}')
            details += [f'{link["rel"]} {link["to"]}' for link in card.get('links', [])]
        w.item(head(card, w.markdown), card['text'], details, level)


def deck_title(w: Writer, title: str, key: str, extra: str = '') -> None:
    w.title(title)
    w.para(f'Deck: {key}{extra}')


def list_view(data: dict[str, Any], markdown: bool, verbose: bool) -> str:
    w = Writer(markdown)
    deck_title(w, data['title'], data['deck'], f' · {data["what"]}')
    groups: dict[str, list[dict[str, Any]]] = {}
    for card in data['cards']:
        groups.setdefault(card['kind'], []).append(card)
    if not groups:
        w.blank()
        w.para('No cards.')
    for kind, items in groups.items():
        w.heading(f'{kind.capitalize()}s ({len(items)})' if not kind.endswith('s') else kind)
        cards(w, items, verbose)
    return w.text()


def show_view(data: dict[str, Any], markdown: bool) -> str:
    w = Writer(markdown)
    w.title(f'{data["id"]} ({data["kind"]}, {data["status"]})')
    w.para(data['text'], indent=0 if markdown else 1)
    w.blank()
    for name in ('date', 'checked', 'accept', 'why'):
        if data.get(name):
            w.para(f'{name.capitalize()}: {data[name]}')
    w.para(f'Added: {data["added"]} by {data["by"].get("agent")} · changed: {data["changed"]}')
    for name, label in (('notes', 'Notes'), ('sources', 'Sources'), ('evidence', 'Evidence')):
        if data.get(name):
            w.heading(label)
            for value in data[name]:
                w.item('-' if not markdown else '', value)
    if data['links']:
        w.heading('Links')
        for link in data['links']:
            if link.get('missing'):
                w.item(link['rel'], f'{link["id"]} (missing)')
            else:
                w.item(link['rel'], f'{head(link, markdown)} {link["text"]}')
    if data['linked from']:
        w.heading('Linked from')
        for link in data['linked from']:
            w.item(f'{link["rel"]} by', f'{head(link, markdown)} {link["text"]}')
    return w.text()


def history_view(data: dict[str, Any], markdown: bool) -> str:
    w = Writer(markdown)
    card = data['card']
    w.title(f'{card["id"]} ({card["kind"]}, {card["status"]})')
    w.para(card['text'], indent=0 if markdown else 1)
    for key, label in (('replaced', 'Replaced'), ('replaced by', 'Replaced by')):
        if data[key]:
            w.heading(label)
            for c in data[key]:
                w.item(
                    head(c, markdown), f'{c["text"]}' + (f' ({c["date"]})' if c.get('date') else '')
                )
    w.heading('Events')
    for event in data['events']:
        what = {
            'add': f'added as {event.get("kind")}, {event.get("status")}',
            'mark': f'marked {event.get("status")}'
            + (f': {event["why"]}' if event.get('why') else ''),
            'edit': 'edited '
            + ', '.join(k for k in ('text', 'date', 'checked', 'accept') if k in event),
            'note': 'noted: '
            + '; '.join(
                event.get('notes', []) + event.get('sources', []) + event.get('evidence', [])
            ),
            'link': f'linked {event.get("rel")} {event.get("to")}',
            'unlink': f'unlinked {event.get("rel")} {event.get("to")}',
        }[event['op']]
        w.item(event['at'][:16].replace('T', ' '), f'{what} ({event.get("by")})')
    return w.text()


def next_text(data: dict[str, Any], markdown: bool) -> str:
    w = Writer(markdown)
    deck_title(
        w, data['title'], data['deck'], ' · unresolved, by the milestone they are due before'
    )
    for milestone in data['milestones']:
        w.heading(f'{milestone["text"]} ({milestone["id"]}, {milestone["status"]})')
        if not milestone['cards']:
            w.para('Nothing unresolved.', indent=2)
        cards(w, milestone['cards'])
    if data['no milestone']:
        w.heading(f'No milestone ({len(data["no milestone"])})')
        cards(w, data['no milestone'])
    return w.text()


def shaky_text(data: dict[str, Any], markdown: bool) -> str:
    w = Writer(markdown)
    deck_title(w, data['title'], data['deck'], ' · what holds only if something unsettled does')
    w.heading(f'In force, on unsettled ground ({len(data["shaky"])})')
    if not data['shaky']:
        w.para('Nothing.', indent=2)
    for card in data['shaky']:
        details = [
            f'rests on {g["id"]} ({g.get("weak") or g.get("why")})'
            + (f': {g["text"]}' if g.get('text') else '')
            for g in card['rests on']
        ]
        details += [
            f'conflicts with {c["id"]} ({c["kind"]}, {c["status"]}): {c["text"]}'
            for c in card['conflicts']
        ]
        w.item(head(card, markdown), card['text'], details)
    w.heading(
        f'Open issues and risks nothing resolves or is due for ({len(data["nothing resolving"])})'
    )
    cards(w, data['nothing resolving'])
    return w.text()


def requirements_text(data: dict[str, Any], markdown: bool) -> str:
    w = Writer(markdown)
    deck_title(w, data['title'], data['deck'], ' · requirements')
    sections = (
        ('to decide', 'To decide: proposed'),
        ('no acceptance criterion', 'Accepted, with no acceptance criterion'),
        ('traced to no need', 'Traced to no need'),
        ('needs nothing serves', 'Needs no live requirement serves'),
    )
    w.heading(f'Conflicts between requirements still in play ({len(data["conflicts"])})')
    for pair in data['conflicts']:
        addressed = ', '.join(f'{d["id"]} ({d["status"]})' for d in pair['addressed by'])
        w.item(
            f'{pair["a"]["id"]} × {pair["b"]["id"]}',
            f'{pair["a"]["text"]} / {pair["b"]["text"]}',
            [f'Addressed by {addressed}'] if addressed else [],
        )
    for key, label in sections:
        w.heading(f'{label} ({len(data[key])})')
        cards(w, data[key])
    w.heading(f'Test sources: accepted, with a criterion ({len(data["test sources"])})')
    for card in data['test sources']:
        w.item(head(card, markdown), card['text'], [f'Accept: {card["accept"]}'])
    return w.text()


def check_text(data: dict[str, Any], markdown: bool) -> str:
    w = Writer(markdown)
    deck_title(w, data['title'], data['deck'], ' · check')
    w.heading(f'Problems ({len(data["problems"])})')
    for problem in data['problems']:
        w.item('-', problem)
    if not data['problems']:
        w.para('None.', indent=2)
    w.heading(f'To triage: unresolved, linked to nothing ({len(data["to triage"])})')
    cards(w, data['to triage'])
    return w.text()


def status_text(data: dict[str, Any], markdown: bool) -> str:
    w = Writer(markdown)
    deck_title(w, data['title'], data['deck'], f' · {data["cards"]} cards')
    w.heading('Cards')
    for row in data['kinds']:
        counts = ', '.join(f'{v} {k}' for k, v in row.items() if k not in ('kind', 'total'))
        w.item(
            f'{row["kind"]:<12}' if not markdown else f'**{row["kind"]}**',
            f'{row["total"]}: {counts}',
        )
    w.heading('Views')
    hints = {
        'check': 'problems in the deck (cards check)',
        'to triage': 'unresolved cards linked to nothing (cards check)',
        'shaky': 'cards in force on unsettled ground (cards shaky)',
        'nothing resolving': 'open issues and risks nothing resolves (cards shaky)',
        'next': 'unresolved cards due before a milestone (cards next)',
        'requirements to decide': 'proposed requirements (cards requirements)',
    }
    for key, count in data['views'].items():
        w.item(f'{count:>4}' if not markdown else f'**{count}**', hints[key])
    return w.text()


def decks_text(data: list[dict[str, Any]], markdown: bool) -> str:
    w = Writer(markdown)
    w.title('Decks')
    if not data:
        w.para('None yet: `cards deck add <key> --title "…"` starts one.')
    for deck in data:
        w.item(deck['key'], f'{deck["title"]} ({deck["unresolved"]} unresolved of {deck["cards"]})')
    return w.text()
