import json
import os
from pathlib import Path

from cards import store

from .helpers import CardsTestCase


class StoreTest(CardsTestCase):
    def test_a_new_deck_is_ready_for_git(self) -> None:
        store.DeckFiles('cutover').create('The cutover')
        path = store.home() / 'decks' / 'cutover'
        self.assertEqual((path / '.gitattributes').read_text(), 'events.jsonl merge=union\n')
        self.assertIn('.lock', (path / '.gitignore').read_text())
        self.assertEqual(json.loads((path / 'deck.json').read_text())['title'], 'The cutover')
        with self.assertRaisesRegex(store.StoreError, 'already exists'):
            store.DeckFiles('cutover').create('Again')

    def test_refuses_bad_keys(self) -> None:
        for key in ('Cutover', '-x', 'a b', ''):
            with self.subTest(key), self.assertRaisesRegex(store.StoreError, 'not a deck key'):
                store.DeckFiles(key)

    def test_home_follows_the_environment(self) -> None:
        self.assertEqual(store.home(), self.tmp / 'store')

    def test_an_invalid_line_is_named(self) -> None:
        deck = store.DeckFiles('cutover')
        deck.create('The cutover')
        deck.events_path.write_text('{"schema": "event/1"\n')
        with self.assertRaisesRegex(store.StoreError, 'events.jsonl:1 is not valid JSON'):
            deck.load()
        deck.events_path.write_text('{"schema": "event/1", "op": "add"}\n')
        with self.assertRaisesRegex(store.StoreError, 'invalid event'):
            deck.load()

    def test_write_stamps_and_appends(self) -> None:
        deck = store.DeckFiles('cutover')
        deck.create('The cutover')

        def build(_deck: object, new_id: object) -> list[dict]:
            return [
                {'op': 'add', 'card': new_id(), 'kind': 'task', 'status': 'open', 'text': f'T{n}.'}
                for n in range(3)
            ]

        events = deck.write(build)
        self.assertEqual(len({e['card'] for e in events}), 3)
        self.assertEqual(len(deck.events_path.read_text().splitlines()), 3)
        self.assertEqual(events[0]['by'], {'agent': 'person', 'session': None})

    def test_a_refused_write_writes_nothing(self) -> None:
        deck = store.DeckFiles('cutover')
        deck.create('The cutover')
        with self.assertRaisesRegex(store.StoreError, 'no card'):
            deck.write(
                lambda _d, new_id: [
                    {
                        'op': 'add',
                        'card': new_id(),
                        'kind': 'task',
                        'status': 'open',
                        'text': 'T.',
                        'links': [{'rel': 'see', 'to': 'c-zzzz'}],
                    }
                ]
            )
        self.assertEqual(deck.events_path.read_text(), '')


class CurrentTest(CardsTestCase):
    def setUp(self) -> None:
        super().setUp()
        for key in ('cutover', 'other'):
            store.DeckFiles(key).create(key)

    def test_nearest_mapping_wins(self) -> None:
        inner = self.project / 'inner'
        inner.mkdir()
        store.map_folder('cutover', self.project, replace=False)
        store.map_folder('other', inner, replace=False)
        (inner / 'deeper').mkdir()
        self.assertEqual(store.current(None, inner / 'deeper')[0].key, 'other')
        self.assertEqual(store.current(None, self.project)[0].key, 'cutover')

    def test_option_then_environment_then_mapping(self) -> None:
        store.map_folder('cutover', self.project, replace=False)
        os.environ['CARDS_DECK'] = 'other'
        self.assertEqual(store.current(None)[0].key, 'other')
        self.assertEqual(store.current('cutover')[0].key, 'cutover')

    def test_refuses_to_guess(self) -> None:
        with self.assertRaisesRegex(store.StoreError, 'no deck for .*Decks: cutover, other'):
            store.current(None, Path('/'))
        with self.assertRaisesRegex(store.StoreError, 'no deck missing'):
            store.current('missing')

    def test_a_mapped_folder_is_kept_unless_replaced(self) -> None:
        store.map_folder('cutover', self.project, replace=False)
        with self.assertRaisesRegex(store.StoreError, 'belongs to deck cutover'):
            store.map_folder('other', self.project, replace=False)
        store.map_folder('other', self.project, replace=True)
        self.assertEqual(store.current(None, self.project)[0].key, 'other')
        store.unmap_folder(self.project)
        with self.assertRaisesRegex(store.StoreError, 'not mapped'):
            store.unmap_folder(self.project)
