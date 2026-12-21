"""The `cards` command (docs/design.md §6)."""

import argparse
import json
import os
import shutil
import sys
from importlib.resources import files
from pathlib import Path
from typing import Any

from . import __version__, model, page, render, store, views

# The shared skills directory, in the home directory or a project, where the skill is installed;
# and where each agent reads skills (in the home directory, in a project), as paper does.
SKILLS = '.agents/skills'
AGENT_SKILL_DIRS: dict[str, tuple[str, str]] = {
    'claude-code': ('.claude/skills', '.claude/skills'),
    'codex': (SKILLS, SKILLS),
    'cursor': ('.cursor/skills', SKILLS),
    'gemini-cli': ('.gemini/skills', SKILLS),
    'github-copilot': ('.copilot/skills', SKILLS),
    'goose': ('.config/goose/skills', SKILLS),
    'opencode': ('.config/opencode/skills', SKILLS),
    'roo': ('.roo/skills', '.roo/skills'),
    'windsurf': ('.codeium/windsurf/skills', '.windsurf/skills'),
}


class Refused(Exception):
    pass


def main(argv: list[str] | None = None) -> int:
    args = parser().parse_args(sys.argv[1:] if argv is None else argv)
    try:
        if getattr(args, 'json', False) and getattr(args, 'format', None):
            raise Refused('give --json or --format, not both')
        output = args.func(args)
    except (store.StoreError, model.Invalid, Refused) as exc:
        print(f'cards: {exc}', file=sys.stderr)
        return 1
    if output:
        sys.stdout.write(output)
    return 0


def _json(data: Any) -> str:
    return json.dumps(data, ensure_ascii=False, indent=1) + '\n'


def _deck(args: argparse.Namespace) -> tuple[store.DeckFiles, model.Deck]:
    files_, _ = store.current(args.deck)
    return files_, files_.load()


def _out(args: argparse.Namespace, data: Any, text: Any) -> str:
    if args.json:
        return _json(data)
    return text(data, args.format == 'markdown')


def _titled(files_: store.DeckFiles, data: dict[str, Any]) -> dict[str, Any]:
    return {'deck': files_.key, 'title': files_.title, **data}


# --- Reading -----------------------------------------------------------------------------------


def cmd_status(args: argparse.Namespace) -> str:
    files_, deck = _deck(args)
    return _out(args, views.status(deck, files_.title), render.status_text)


def cmd_list(args: argparse.Namespace) -> str:
    files_, deck = _deck(args)
    for kind in args.kind or []:
        model.check_kind(kind)
    for status in args.status or []:
        if not any(status in statuses for statuses in model.KINDS.values()):
            raise Refused(f'no kind of card is ever {status!r}')
    found = views.select(deck, args.kind, args.status, args.all)
    if args.since:
        since = views.since_date(args.since)
        found = [c for c in found if c.changed[:10] >= since]
    what = 'every card' if args.all else 'unresolved' if not args.status else ', '.join(args.status)
    if args.kind:
        what += ' ' + ', '.join(f'{k}s' for k in args.kind)
    if args.since:
        what += f', changed since {views.since_date(args.since)}'
    cards = [c.as_dict() if (args.verbose or args.json) else views.summary(c) for c in found]
    data = _titled(files_, {'what': what, 'cards': cards})
    if args.json:
        return _json(data)
    return render.list_view(data, args.format == 'markdown', args.verbose)


def cmd_show(args: argparse.Namespace) -> str:
    _, deck = _deck(args)
    out = []
    for given in args.ids:
        out.append(_out(args, views.show(deck, deck.find(given)), render.show_view))
    return '\n'.join(out)


def cmd_history(args: argparse.Namespace) -> str:
    _, deck = _deck(args)
    return _out(args, views.history(deck, deck.find(args.id)), render.history_view)


def cmd_next(args: argparse.Namespace) -> str:
    files_, deck = _deck(args)
    return _out(args, _titled(files_, views.next_view(deck)), render.next_text)


def cmd_shaky(args: argparse.Namespace) -> str:
    files_, deck = _deck(args)
    if args.days < 0:
        raise Refused('--days must be 0 or more')
    return _out(args, _titled(files_, views.shaky(deck, stale_days=args.days)), render.shaky_text)


def cmd_requirements(args: argparse.Namespace) -> str:
    files_, deck = _deck(args)
    return _out(args, _titled(files_, views.requirements(deck)), render.requirements_text)


def cmd_check(args: argparse.Namespace) -> str:
    files_, deck = _deck(args)
    return _out(args, _titled(files_, views.check(deck)), render.check_text)


def _terminal() -> bool:
    return sys.stdout.isatty()


def cmd_html(args: argparse.Namespace) -> str:
    files_, deck = _deck(args)
    text = page.render(page.data(deck, files_.title))
    if args.file in (None, '-'):
        if args.file is None and _terminal():
            raise Refused(
                f'give a file to write the page to, outside the store and any hidden folder, '
                f'e.g. `cards html ~/Documents/{files_.key}.html`; or `-` for standard output'
            )
        return text
    path = Path(args.file).expanduser()
    if path.is_dir():
        raise Refused(f'{path} is a folder: give a file name, e.g. {path / (files_.key + ".html")}')
    if not path.parent.is_dir():
        raise Refused(f'no folder {path.parent}: create it, or give a file in an existing one')
    path.write_text(text, encoding='utf-8')
    return f'Wrote {len(deck.cards)} cards of {files_.key} to {path.resolve()}\n'


# --- Recording ---------------------------------------------------------------------------------


def _links(given: list[str], deck: model.Deck) -> list[dict[str, str]]:
    links = []
    for value in given:
        rel, sep, to = value.partition(':')
        if not sep or not to:
            raise Refused(f'--link takes <link>:<card>, like rests-on:c-7f3a: {value!r}')
        model.check_rel(rel)
        links.append({'rel': rel, 'to': deck.find(to).id})
    return links


def _done(args: argparse.Namespace, files_: store.DeckFiles, events: list[dict[str, Any]]) -> str:
    if args.json:
        return _json(events)
    deck = files_.load()
    lines = []
    for event in events:
        card = deck.cards[event['card']]
        verb = {
            'add': 'Added',
            'mark': 'Marked',
            'edit': 'Edited',
            'note': 'Noted on',
            'link': f'Linked {event.get("rel")} {event.get("to")} from',
            'unlink': f'Unlinked {event.get("rel")} {event.get("to")} from',
        }[event['op']]
        lines.append(f'{verb} {files_.key}#{card.id} ({card.kind}, {card.status})\n')
    return ''.join(dict.fromkeys(lines))


def cmd_add(args: argparse.Namespace) -> str:
    files_, _ = store.current(args.deck)
    model.check_kind(args.kind)
    status = args.status or model.default_status(args.kind)
    model.check_status(args.kind, status)

    def build(deck: model.Deck, new_id: Any) -> list[dict[str, Any]]:
        event = {
            'op': 'add',
            'card': new_id(),
            'kind': args.kind,
            'status': status,
            'text': args.text,
        }
        for name in ('date', 'checked', 'accept'):
            if getattr(args, name):
                event[name] = getattr(args, name)
        for name, given in (
            ('notes', args.note),
            ('sources', args.source),
            ('evidence', args.evidence),
        ):
            if given:
                event[name] = given
        if args.link:
            event['links'] = _links(args.link, deck)
        return [event]

    return _done(args, files_, files_.write(build))


def cmd_mark(args: argparse.Namespace) -> str:
    files_, _ = store.current(args.deck)

    def build(deck: model.Deck, new_id: Any) -> list[dict[str, Any]]:
        card = deck.find(args.id)
        model.check_status(card.kind, args.status)
        if args.status == card.status:
            raise Refused(f'{card.id} is already {card.status}')
        if not args.why and args.status not in model.NO_REASON:
            raise Refused(
                f'marking a {card.kind} {args.status} needs a reason: give it after the status'
            )
        event = {'op': 'mark', 'card': card.id, 'status': args.status}
        if args.why:
            event['why'] = args.why
        return [event]

    return _done(args, files_, files_.write(build))


def cmd_edit(args: argparse.Namespace) -> str:
    files_, _ = store.current(args.deck)

    def build(deck: model.Deck, new_id: Any) -> list[dict[str, Any]]:
        card = deck.find(args.id)
        event: dict[str, Any] = {'op': 'edit', 'card': card.id}
        for name in model.FIELDS:
            if getattr(args, name) is not None:
                event[name] = getattr(args, name)
        if args.why:
            event['why'] = args.why
        return [event]

    return _done(args, files_, files_.write(build))


def cmd_note(args: argparse.Namespace) -> str:
    files_, _ = store.current(args.deck)

    def build(deck: model.Deck, new_id: Any) -> list[dict[str, Any]]:
        card = deck.find(args.id)
        event: dict[str, Any] = {'op': 'note', 'card': card.id}
        for name, given in (
            ('notes', [args.text] if args.text else []),
            ('sources', args.source),
            ('evidence', args.evidence),
        ):
            if given:
                event[name] = given
        return [event]

    return _done(args, files_, files_.write(build))


def cmd_link(args: argparse.Namespace) -> str:
    files_, _ = store.current(args.deck)
    model.check_rel(args.rel)

    def build(deck: model.Deck, new_id: Any) -> list[dict[str, Any]]:
        card = deck.find(args.id)
        events = []
        for given in args.targets:
            target = deck.find(given)
            linked = (args.rel, target.id) in card.links
            if args.op == 'link' and linked:
                raise Refused(f'{card.id} already {args.rel} {target.id}')
            if args.op == 'unlink' and not linked:
                raise Refused(f'{card.id} has no {args.rel} link to {target.id}')
            events.append({'op': args.op, 'card': card.id, 'rel': args.rel, 'to': target.id})
        return events

    return _done(args, files_, files_.write(build))


# --- Configuring: the developer's ----------------------------------------------------------------


def cmd_deck_add(args: argparse.Namespace) -> str:
    deck = store.DeckFiles(args.key)
    deck.create(args.title)
    return f'Added deck {args.key}: {args.title}\nMap a folder to it: cards deck map {args.key} <folder>\n'


def cmd_deck_update(args: argparse.Namespace) -> str:
    deck = store.DeckFiles(args.key)
    if not deck.exists():
        raise Refused(f'no deck {args.key}')
    deck.update(args.title)
    return f'Updated deck {args.key}: {args.title}\n'


def cmd_deck_list(args: argparse.Namespace) -> str:
    data = []
    for files_ in store.decks():
        deck = files_.load()
        data.append(
            {
                'key': files_.key,
                'title': files_.title,
                'path': str(files_.path),
                'cards': len(deck.cards),
                'unresolved': sum(c.unresolved for c in deck.cards.values()),
                'folders': [m['path'] for m in store.mappings() if m['deck'] == files_.key],
            }
        )
    return _json(data) if args.json else render.decks_text(data, args.format == 'markdown')


def cmd_deck_map(args: argparse.Namespace) -> str:
    if not store.DeckFiles(args.key).exists():
        raise Refused(f'no deck {args.key}: `cards deck add {args.key} --title "…"` starts it')
    return (
        f'Mapped {store.map_folder(args.key, Path(args.path), args.replace)} to deck {args.key}\n'
    )


def cmd_deck_unmap(args: argparse.Namespace) -> str:
    return f'Unmapped {store.unmap_folder(Path(args.path))}\n'


# --- Skills ------------------------------------------------------------------------------------


def skill_text() -> str:
    return (files('cards') / 'skill' / 'SKILL.md').read_text(encoding='utf-8')


def cmd_skills(args: argparse.Namespace) -> str:
    if args.action == 'show':
        return skill_text()
    if args.project is None:
        base, scope = Path.home(), 0
    else:
        base, scope = Path(args.project).expanduser().resolve(), 1
        if not base.is_dir():
            raise Refused(f'no directory at {base}: give --project an existing project directory')
    shared = base / SKILLS / 'cards'
    agents = list(dict.fromkeys(args.agent or []))
    targets = [base / AGENT_SKILL_DIRS[agent][scope] / 'cards' for agent in agents]
    if args.dir:
        targets.append(Path(args.dir).expanduser().resolve() / 'cards')
    out = [_install_copy(shared, replace_link=False)]
    for target in dict.fromkeys(targets):
        if target.parent.resolve() == shared.parent.resolve():
            continue
        out.append(_install_copy(target, replace_link=True) if args.copy else _link(target, shared))
    return ''.join(out)


def _install_copy(path: Path, replace_link: bool) -> str:
    if path.is_symlink():
        if not replace_link:
            raise Refused(f'{path} is a link: remove it, and cards installs its skill there')
        path.unlink()
    elif path.exists() and not path.is_dir():
        raise Refused(f'{path} is a file, not a skill directory: remove it, then install again')
    path.mkdir(parents=True, exist_ok=True)
    (path / 'SKILL.md').write_text(skill_text(), encoding='utf-8')
    return f'Installed the cards skill at {path / "SKILL.md"}\n'


def _link(path: Path, shared: Path) -> str:
    if path.is_symlink():
        path.unlink()
    elif path.is_dir():
        others = sorted(p.name for p in path.iterdir() if p.name != 'SKILL.md')
        if others:
            raise Refused(
                f'{path} holds {", ".join(others)} as well as a skill, so cards leaves it: '
                'remove it, or give --copy to update its SKILL.md in place'
            )
        shutil.rmtree(path)
    elif path.exists():
        raise Refused(f'{path} is a file, not a skill directory: remove it, then install again')
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        path.symlink_to(
            os.path.relpath(shared.resolve(), path.parent.resolve()), target_is_directory=True
        )
    except OSError as exc:
        raise Refused(f'could not link {path} to {shared} ({exc.strerror}): give --copy') from exc
    return f'Linked {path} to {shared}\n'


# --- Arguments ---------------------------------------------------------------------------------


def parser() -> argparse.ArgumentParser:
    top = argparse.ArgumentParser(
        prog='cards',
        description='Planning as cards: questions, facts, assumptions, decisions, issues and '
        'requirements, linked, one deck per piece of work.',
    )
    top.add_argument('--version', action='version', version=f'cards {__version__}')
    commands = top.add_subparsers(required=True, metavar='<command>')

    def deck_option(cmd: argparse.ArgumentParser) -> None:
        cmd.add_argument(
            '--deck', '-d', help='the deck (default: $CARDS_DECK, then the folder mapping)'
        )

    def output_options(cmd: argparse.ArgumentParser, formats: bool = True) -> None:
        cmd.add_argument('--json', action='store_true', help='print JSON, for agents')
        if formats:
            cmd.add_argument(
                '--format', choices=['text', 'markdown'], help='text (default) or markdown'
            )

    def reader(name: str, func: Any, help: str) -> argparse.ArgumentParser:
        cmd = commands.add_parser(name, help=help)
        deck_option(cmd)
        output_options(cmd)
        cmd.set_defaults(func=func)
        return cmd

    reader('status', cmd_status, 'the deck at a glance')
    cmd = reader('list', cmd_list, 'cards, unresolved by default')
    cmd.add_argument(
        '--kind', '-k', action='append', help=f'one of: {", ".join(model.KINDS)} (repeatable)'
    )
    cmd.add_argument(
        '--status', '-s', action='append', help='only cards with this status (repeatable)'
    )
    cmd.add_argument('--all', '-a', action='store_true', help='every card, resolved too')
    cmd.add_argument('--since', help='changed since a date (YYYY-MM-DD), today, or <n>d')
    cmd.add_argument('--verbose', '-v', action='store_true', help='with notes, sources and links')
    cmd = reader('show', cmd_show, 'cards in full, with the cards that link to them')
    cmd.add_argument('ids', nargs='+', metavar='id')
    cmd = reader('history', cmd_history, "a card's events, and what it replaced or was replaced by")
    cmd.add_argument('id')
    reader('next', cmd_next, 'unresolved cards by the milestone they are due before')
    cmd = reader('shaky', cmd_shaky, 'cards in force resting on something unsettled')
    cmd.add_argument(
        '--days', type=int, default=views.STALE_DAYS, help='a fact checked longer ago is stale'
    )
    reader('requirements', cmd_requirements, 'requirements to decide, conflicts and gaps')
    reader('check', cmd_check, "the deck's own problems, and cards to triage")
    cmd = commands.add_parser('html', help='the deck as one page to browse, written to a file')
    cmd.add_argument('file', nargs='?', help='where to write it (- for standard output)')
    deck_option(cmd)
    cmd.set_defaults(func=cmd_html)

    cmd = commands.add_parser('add', help='add a card: its kind and text are enough')
    cmd.add_argument('kind', help=', '.join(model.KINDS))
    cmd.add_argument('text', help='the card, in one or two sentences that stand on their own')
    cmd.add_argument('--status', help="a status other than the kind's first")
    cmd.add_argument('--note', '-n', action='append', help='a note: the reasoning (repeatable)')
    cmd.add_argument('--source', action='append', help='where it came from (repeatable)')
    cmd.add_argument('--evidence', '-e', action='append', help='what shows it (repeatable)')
    cmd.add_argument('--date', help='when it was decided or happened, YYYY-MM-DD')
    cmd.add_argument('--checked', help='for a fact: when it was last checked, YYYY-MM-DD')
    cmd.add_argument('--accept', help='for a requirement: its acceptance criterion')
    cmd.add_argument(
        '--link', '-l', action='append', help='<link>:<card>, e.g. rests-on:c-7f3a (repeatable)'
    )
    deck_option(cmd)
    output_options(cmd, formats=False)
    cmd.set_defaults(func=cmd_add)

    cmd = commands.add_parser('mark', help="change a card's status")
    cmd.add_argument('id')
    cmd.add_argument('status')
    cmd.add_argument('why', nargs='?', help='the reason; needed unless the card is settled or done')
    deck_option(cmd)
    output_options(cmd, formats=False)
    cmd.set_defaults(func=cmd_mark)

    cmd = commands.add_parser('edit', help="change a card's text, dates or acceptance criterion")
    cmd.add_argument('id')
    cmd.add_argument('--text')
    cmd.add_argument('--date')
    cmd.add_argument('--checked')
    cmd.add_argument('--accept')
    cmd.add_argument('--why', help='why it changed')
    deck_option(cmd)
    output_options(cmd, formats=False)
    cmd.set_defaults(func=cmd_edit)

    cmd = commands.add_parser('note', help='add a note, a source or evidence to a card')
    cmd.add_argument('id')
    cmd.add_argument('text', nargs='?', help='the note')
    cmd.add_argument('--source', action='append', default=[])
    cmd.add_argument('--evidence', '-e', action='append', default=[])
    deck_option(cmd)
    output_options(cmd, formats=False)
    cmd.set_defaults(func=cmd_note)

    for op, help in (('link', 'link a card to others'), ('unlink', 'remove a link')):
        cmd = commands.add_parser(op, help=help)
        cmd.add_argument('id')
        cmd.add_argument('rel', help=', '.join(model.RELS))
        cmd.add_argument('targets', nargs='+', metavar='target')
        deck_option(cmd)
        output_options(cmd, formats=False)
        cmd.set_defaults(func=cmd_link, op=op)

    group = commands.add_parser('deck', help="configure decks: the developer's, not an agent's")
    decks = group.add_subparsers(required=True, metavar='<action>')
    cmd = decks.add_parser('add', help='start a deck')
    cmd.add_argument('key')
    cmd.add_argument('--title', required=True)
    cmd.set_defaults(func=cmd_deck_add)
    cmd = decks.add_parser('update', help="change a deck's title")
    cmd.add_argument('key')
    cmd.add_argument('--title', required=True)
    cmd.set_defaults(func=cmd_deck_update)
    cmd = decks.add_parser('list', help='the decks')
    output_options(cmd)
    cmd.set_defaults(func=cmd_deck_list)
    cmd = decks.add_parser('map', help='map a folder (default .) to a deck')
    cmd.add_argument('key')
    cmd.add_argument('path', nargs='?', default='.')
    cmd.add_argument('--replace', action='store_true', help='take the folder from another deck')
    cmd.set_defaults(func=cmd_deck_map)
    cmd = decks.add_parser('unmap', help="remove a folder's mapping")
    cmd.add_argument('path', nargs='?', default='.')
    cmd.set_defaults(func=cmd_deck_unmap)

    group = commands.add_parser('skills', help="install or show cards' skill for agents")
    actions = group.add_subparsers(required=True, metavar='<action>', dest='action')
    cmd = actions.add_parser('install', help='install the skill for every agent session')
    cmd.add_argument('--agent', '-a', action='append', choices=sorted(AGENT_SKILL_DIRS))
    cmd.add_argument('--project', nargs='?', const='.', help='install in a project instead')
    cmd.add_argument('--copy', action='store_true', help='copy rather than link')
    cmd.add_argument('--dir', help='also install into this skills directory')
    cmd.set_defaults(func=cmd_skills)
    cmd = actions.add_parser('show', help='print the skill')
    cmd.set_defaults(func=cmd_skills)
    return top
