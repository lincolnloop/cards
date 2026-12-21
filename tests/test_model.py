import unittest

from cards import model


def event(
    op: str, card: str = 'c-aaaa', at: str = '2026-12-01T10:00:00Z', **fields: object
) -> dict:
    return {'schema': model.SCHEMA, 'op': op, 'card': card, 'at': at, **fields}


def add(card: str, kind: str = 'question', status: str = 'open', **fields: object) -> dict:
    return event('add', card, kind=kind, status=status, text=f'Card {card}.', **fields)


class ValidateTest(unittest.TestCase):
    def test_a_well_formed_add(self) -> None:
        model.validate(add('c-aaaa', links=[{'rel': 'see', 'to': 'c-bbbb'}]))

    def test_refuses_malformed_events(self) -> None:
        cases = {
            'schema': {**add('c-aaaa'), 'schema': 'event/0'},
            'unknown op': event('rename'),
            'card must be an id': add('aaaa'),
            'unknown kind': add('c-aaaa', kind='bug'),
            'never': add('c-aaaa', status='done'),
            'needs text': {**add('c-aaaa'), 'text': '  '},
            'must be a date': add('c-aaaa', checked='last week'),
            'not a real date': add('c-aaaa', checked='2026-02-30'),
            'changes nothing': event('edit'),
            'adds nothing': event('note'),
            'list of text': add('c-aaaa', notes='one'),
            'unknown link': add('c-aaaa', links=[{'rel': 'blocks', 'to': 'c-bbbb'}]),
            'must name a card': event('link', rel='see', to='bbbb'),
        }
        for message, bad in cases.items():
            with self.subTest(message), self.assertRaisesRegex(model.Invalid, message):
                model.validate(bad)


class DeckTest(unittest.TestCase):
    def test_replays_events_in_time_order(self) -> None:
        # A union merge can put a clone's events after later ones: time decides.
        deck = model.Deck(
            'd',
            [
                event('mark', at='2026-12-02T00:00:00Z', status='answered'),
                add('c-aaaa'),
                event('edit', at='2026-12-03T00:00:00Z', text='Reworded.'),
            ],
        )
        card = deck.cards['c-aaaa']
        self.assertEqual(
            (card.status, card.text, card.cls), ('answered', 'Reworded.', model.CLOSED)
        )
        self.assertEqual(deck.problems, [])

    def test_reports_what_a_merge_leaves_behind(self) -> None:
        deck = model.Deck(
            'd', [add('c-aaaa'), add('c-aaaa'), event('mark', card='c-zzzz', status='done')]
        )
        self.assertEqual(len(deck.problems), 2)
        self.assertIn('added twice', deck.problems[0])

    def test_links_to_a_missing_card_are_kept_when_read(self) -> None:
        deck = model.Deck('d', [add('c-aaaa', links=[{'rel': 'see', 'to': 'c-bbbb'}])])
        self.assertEqual(deck.cards['c-aaaa'].links, [('see', 'c-bbbb')])

    def test_strict_apply_refuses_bad_links(self) -> None:
        deck = model.Deck('d', [add('c-aaaa'), add('c-bbbb', kind='task')])
        with self.assertRaisesRegex(model.Invalid, 'no card c-cccc'):
            deck.apply(event('link', rel='see', to='c-cccc'))
        with self.assertRaisesRegex(model.Invalid, 'links to a milestone'):
            deck.apply(event('link', rel='due', to='c-bbbb'))
        with self.assertRaisesRegex(model.Invalid, 'itself'):
            deck.apply(event('link', rel='see', to='c-aaaa'))

    def test_unlink_and_notes(self) -> None:
        deck = model.Deck(
            'd',
            [
                add('c-bbbb'),
                add('c-aaaa', links=[{'rel': 'see', 'to': 'c-bbbb'}], sources=['PAR-1']),
                event('note', at='2026-12-02T00:00:00Z', notes=['Why.'], evidence=['#42']),
                event('unlink', at='2026-12-03T00:00:00Z', rel='see', to='c-bbbb'),
            ],
        )
        card = deck.cards['c-aaaa']
        self.assertEqual(
            (card.links, card.sources, card.notes, card.evidence),
            ([], ['PAR-1'], ['Why.'], ['#42']),
        )
        self.assertEqual(deck.incoming('c-bbbb'), [])

    def test_find_accepts_short_and_qualified_ids(self) -> None:
        deck = model.Deck('d', [add('c-aaaa')])
        for given in ('c-aaaa', 'aaaa', 'd#c-aaaa'):
            self.assertEqual(deck.find(given).id, 'c-aaaa')
        with self.assertRaisesRegex(model.Invalid, 'no card c-zzzz'):
            deck.find('zzzz')

    def test_every_kind_has_classes_for_its_statuses(self) -> None:
        for kind, statuses in model.KINDS.items():
            self.assertIn(model.default_status(kind), statuses)
            self.assertTrue(
                set(statuses.values()) <= {model.OPEN, model.PARKED, model.SETTLED, model.CLOSED}
            )
