"""The store: plain files in the developer's data directory (docs/design.md §5).

```
$CARDS_HOME (default $XDG_DATA_HOME/cards, or ~/.local/share/cards)
  mappings.json          which folders belong to which deck
  decks/<key>/
    deck.json            key, title, created
    events.jsonl         one event per line, append-only; the cards are derived from it
    .gitattributes       `events.jsonl merge=union`, for a deck kept in git
    .gitignore           the lock file
```

Every write to a deck happens under an exclusive lock on its folder, so sessions writing at the
same moment neither lose an event nor give two cards one id. Nothing is rewritten in place except
`deck.json` and `mappings.json`, which hold no history.
"""

import fcntl
import json
import os
import re
import secrets
import string
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from . import model

KEY = re.compile(r'[a-z0-9][a-z0-9-]{0,62}')
ID_CHARS = string.digits + string.ascii_lowercase


class StoreError(Exception):
    pass


def home() -> Path:
    if given := os.environ.get('CARDS_HOME'):
        return Path(given).expanduser()
    base = os.environ.get('XDG_DATA_HOME') or str(Path.home() / '.local' / 'share')
    return Path(base).expanduser() / 'cards'


def now() -> str:
    return datetime.now(UTC).strftime('%Y-%m-%dT%H:%M:%SZ')


def who() -> dict[str, Any]:
    """Who is writing: `$CARDS_AGENT` and `$CARDS_SESSION` if set, else detected from the
    agent's environment, else the person at the keyboard."""
    agent = os.environ.get('CARDS_AGENT')
    session = os.environ.get('CARDS_SESSION')
    if agent is None and os.environ.get('CLAUDECODE'):
        agent = 'claude-code'
        session = session or os.environ.get('CLAUDE_CODE_SESSION_ID')
    return {'agent': agent or 'person', 'session': session or None}


@contextmanager
def locked(directory: Path) -> Iterator[None]:
    with (directory / '.lock').open('w') as handle:
        fcntl.flock(handle, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(handle, fcntl.LOCK_UN)


def read_json(path: Path, default: Any) -> Any:
    if not path.exists():
        return default
    try:
        return json.loads(path.read_text(encoding='utf-8'))
    except json.JSONDecodeError as exc:
        raise StoreError(f'{path} is not valid JSON: {exc.msg}') from exc


def write_json(path: Path, data: Any) -> None:
    """Replace a small JSON file atomically."""
    temporary = path.with_name(path.name + '.tmp')
    temporary.write_text(json.dumps(data, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    temporary.replace(path)


def check_key(key: str) -> None:
    if not KEY.fullmatch(key):
        raise StoreError(
            f'{key!r} is not a deck key: lowercase letters, digits and dashes, '
            'starting with a letter or digit'
        )


class DeckFiles:
    """One deck's folder in the store."""

    def __init__(self, key: str) -> None:
        check_key(key)
        self.key = key
        self.path = home() / 'decks' / key

    @property
    def events_path(self) -> Path:
        return self.path / 'events.jsonl'

    def exists(self) -> bool:
        return (self.path / 'deck.json').exists()

    @property
    def meta(self) -> dict[str, Any]:
        return read_json(self.path / 'deck.json', {'key': self.key})

    @property
    def title(self) -> str:
        return self.meta.get('title') or self.key

    def create(self, title: str) -> None:
        if self.exists():
            raise StoreError(f'deck {self.key} already exists')
        self.path.mkdir(parents=True, exist_ok=True)
        write_json(self.path / 'deck.json', {'key': self.key, 'title': title, 'created': now()})
        (self.path / '.gitattributes').write_text('events.jsonl merge=union\n', encoding='utf-8')
        (self.path / '.gitignore').write_text('.lock\n*.tmp\n', encoding='utf-8')
        self.events_path.touch()

    def update(self, title: str) -> None:
        write_json(self.path / 'deck.json', {**self.meta, 'title': title})

    def events(self) -> list[dict[str, Any]]:
        if not self.exists():
            raise StoreError(f'no deck {self.key}: `cards deck list` shows the decks')
        found = []
        text = self.events_path.read_text(encoding='utf-8') if self.events_path.exists() else ''
        for number, line in enumerate(text.splitlines(), 1):
            if not line.strip():
                continue
            try:
                found.append(json.loads(line))
            except json.JSONDecodeError as exc:
                raise StoreError(
                    f'{self.events_path}:{number} is not valid JSON: {exc.msg}'
                ) from exc
        return found

    def load(self) -> model.Deck:
        try:
            return model.Deck(self.key, self.events())
        except model.Invalid as exc:
            raise StoreError(f'deck {self.key} has an invalid event: {exc}') from exc

    def write(self, build: Any) -> list[dict[str, Any]]:
        """Under the deck's lock, read the deck, let `build(deck, new_id)` make the events to
        add, check each against the deck, and append them. Returns the events written."""
        if not self.exists():
            raise StoreError(f'no deck {self.key}: `cards deck list` shows the decks')
        with locked(self.path):
            deck = self.load()
            issued: set[str] = set()

            def new_id() -> str:
                while True:
                    card_id = 'c-' + ''.join(secrets.choice(ID_CHARS) for _ in range(4))
                    if card_id not in deck.cards and card_id not in issued:
                        issued.add(card_id)
                        return card_id

            events = build(deck, new_id)
            stamp, by = now(), who()
            for event in events:
                event.update({'schema': model.SCHEMA, 'at': stamp, 'by': by})
                try:
                    deck.apply(event)
                except model.Invalid as exc:
                    raise StoreError(str(exc)) from exc
            with self.events_path.open('a', encoding='utf-8') as handle:
                for event in events:
                    handle.write(json.dumps(event, ensure_ascii=False) + '\n')
            return events


def decks() -> list[DeckFiles]:
    root = home() / 'decks'
    if not root.is_dir():
        return []
    return [DeckFiles(p.name) for p in sorted(root.iterdir()) if (p / 'deck.json').exists()]


# --- Which deck --------------------------------------------------------------------------------


def _mappings_path() -> Path:
    return home() / 'mappings.json'


def mappings() -> list[dict[str, str]]:
    return [
        m
        for m in read_json(_mappings_path(), [])
        if isinstance(m, dict) and isinstance(m.get('path'), str) and isinstance(m.get('deck'), str)
    ]


def map_folder(key: str, folder: Path, replace: bool) -> str:
    folder = folder.expanduser().resolve()
    found = mappings()
    taken = [m for m in found if m['path'] == str(folder) and m['deck'] != key]
    if taken and not replace:
        raise StoreError(
            f'{folder} belongs to deck {taken[0]["deck"]}: give --replace to map it to {key}'
        )
    kept = [m for m in found if m['path'] != str(folder)]
    home().mkdir(parents=True, exist_ok=True)
    write_json(_mappings_path(), [*kept, {'path': str(folder), 'deck': key}])
    return str(folder)


def unmap_folder(folder: Path) -> str:
    folder = folder.expanduser().resolve()
    found = mappings()
    kept = [m for m in found if m['path'] != str(folder)]
    if len(kept) == len(found):
        raise StoreError(f'{folder} is not mapped to a deck')
    write_json(_mappings_path(), kept)
    return str(folder)


def current(given: str | None, cwd: Path | None = None) -> tuple[DeckFiles, str]:
    """The deck a command is for, and how it was found: `--deck`, then `$CARDS_DECK`, then the
    nearest mapped folder. Refuses, listing the decks, rather than guess."""
    if given:
        found, how = DeckFiles(given), 'given with --deck'
    elif env := os.environ.get('CARDS_DECK'):
        found, how = DeckFiles(env), 'from $CARDS_DECK'
    else:
        cwd = (cwd or Path.cwd()).resolve()
        best = None
        for m in mappings():
            path = Path(m['path'])
            if (cwd == path or path in cwd.parents) and (
                best is None or len(m['path']) > len(best['path'])
            ):
                best = m
        if best is None:
            names = ', '.join(d.key for d in decks()) or 'none yet'
            raise StoreError(
                f'no deck for {cwd}. Give --deck <key> or set $CARDS_DECK, or ask the developer '
                f'to map this folder: `cards deck map <key> {cwd}`. Decks: {names}'
            )
        found, how = DeckFiles(best['deck']), f'mapped from {best["path"]}'
    if not found.exists():
        raise StoreError(f'no deck {found.key}: `cards deck list` shows the decks')
    return found, how
