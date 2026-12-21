import unittest
from datetime import date

from cards import model, views

from .test_model import add, event


def deck(*events: dict) -> model.Deck:
    return model.Deck('d', list(events))


class ViewsTest(unittest.TestCase):
    def test_next_inherits_due_through_part_of(self) -> None:
        d = deck(
            add('c-m001', kind='milestone', status='planned'),
            add(
                'c-m002',
                kind='milestone',
                status='planned',
                links=[{'rel': 'after', 'to': 'c-m001'}],
            ),
            add('c-task', kind='task', links=[{'rel': 'due', 'to': 'c-m002'}]),
            add(
                'c-part',
                kind='assumption',
                status='unverified',
                links=[{'rel': 'part-of', 'to': 'c-task'}],
            ),
            add('c-free'),
            add('c-done', kind='task', status='done', links=[{'rel': 'due', 'to': 'c-m001'}]),
        )
        data = views.next_view(d)
        self.assertEqual([m['id'] for m in data['milestones']], ['c-m001', 'c-m002'])
        self.assertEqual(data['milestones'][0]['cards'], [])
        self.assertEqual([c['id'] for c in data['milestones'][1]['cards']], ['c-part', 'c-task'])
        self.assertEqual([c['id'] for c in data['no milestone']], ['c-free'])

    def test_shaky_follows_rests_on_and_dates(self) -> None:
        d = deck(
            add('c-fact', kind='fact', status='current', checked='2026-10-01'),
            add('c-asum', kind='assumption', status='unverified'),
            add(
                'c-prov',
                kind='decision',
                status='provisional',
                links=[{'rel': 'rests-on', 'to': 'c-asum'}],
            ),
            add(
                'c-firm',
                kind='decision',
                status='decided',
                links=[{'rel': 'rests-on', 'to': 'c-prov'}, {'rel': 'rests-on', 'to': 'c-fact'}],
            ),
            add('c-safe', kind='decision', status='decided'),
            add('c-issu', kind='issue'),
            add('c-fixd', kind='issue', links=[{'rel': 'due', 'to': 'c-mile'}]),
            add('c-mile', kind='milestone', status='planned'),
        )
        data = views.shaky(d, today=date(2026, 12, 21))
        firm = next(s for s in data['shaky'] if s['id'] == 'c-firm')
        self.assertEqual(
            {g['id']: g['weak'] for g in firm['rests on']},
            {
                'c-prov': 'provisional',
                'c-fact': 'fact, checked 81 days ago',
                'c-asum': 'assumption, unverified',
            },
        )
        self.assertNotIn('c-safe', [s['id'] for s in data['shaky']])
        self.assertEqual([c['id'] for c in data['nothing resolving']], ['c-issu'])
        fresh = views.shaky(d, today=date(2026, 10, 2))['shaky']
        firm = next(s for s in fresh if s['id'] == 'c-firm')
        self.assertNotIn('c-fact', [g['id'] for g in firm['rests on']])

    def test_requirements(self) -> None:
        d = deck(
            add('c-need', kind='need', status='current'),
            add('c-lone', kind='need', status='current'),
            add(
                'c-r001',
                kind='requirement',
                status='accepted',
                accept='It prints an id.',
                links=[{'rel': 'derives-from', 'to': 'c-need'}],
            ),
            add('c-r002', kind='requirement', status='accepted'),
            add(
                'c-r003',
                kind='requirement',
                status='proposed',
                links=[{'rel': 'conflicts', 'to': 'c-r002'}],
            ),
            add(
                'c-dec1',
                kind='decision',
                status='proposed',
                links=[{'rel': 'satisfies', 'to': 'c-r003'}],
            ),
        )
        data = views.requirements(d)
        self.assertEqual([c['id'] for c in data['to decide']], ['c-r003'])
        self.assertEqual([c['id'] for c in data['no acceptance criterion']], ['c-r002'])
        self.assertEqual([c['id'] for c in data['traced to no need']], ['c-r002', 'c-r003'])
        self.assertEqual([c['id'] for c in data['needs nothing serves']], ['c-lone'])
        self.assertEqual(data['conflicts'][0]['addressed by'][0]['id'], 'c-dec1')
        self.assertEqual(data['test sources'][0]['accept'], 'It prints an id.')

    def test_check(self) -> None:
        d = deck(
            add('c-old1', kind='decision', status='superseded'),
            add('c-q001', status='answered'),
            add('c-q002'),
            add(
                'c-ans1',
                kind='decision',
                status='decided',
                links=[{'rel': 'answers', 'to': 'c-q002'}],
            ),
            add(
                'c-new1',
                kind='decision',
                status='decided',
                links=[{'rel': 'supersedes', 'to': 'c-old2'}],
            ),
            add('c-old2', kind='decision', status='decided'),
            add('c-fact', kind='fact', status='current'),
            add('c-lone', kind='task'),
            add('c-brkn', kind='task', links=[{'rel': 'see', 'to': 'c-gone'}]),
        )
        problems = '\n'.join(views.check(d)['problems'])
        for expected in (
            'c-old1 is superseded, but nothing supersedes it',
            'c-q001 is answered, but no card answers it',
            'c-q002 is still open, but c-ans1 settles it',
            'c-new1 supersedes c-old2, which is still decided',
            'c-fact is a fact with no date',
            'c-brkn see c-gone: no such card',
        ):
            self.assertIn(expected, problems)
        self.assertEqual([c['id'] for c in views.check(d)['to triage']], ['c-lone'])

    def test_history_follows_supersedes_both_ways(self) -> None:
        d = deck(
            add('c-v001', kind='decision', status='superseded'),
            add(
                'c-v002',
                kind='decision',
                status='superseded',
                links=[{'rel': 'supersedes', 'to': 'c-v001'}],
            ),
            add(
                'c-v003',
                kind='decision',
                status='decided',
                links=[{'rel': 'supersedes', 'to': 'c-v002'}],
            ),
            event('mark', card='c-v002', at='2026-12-02T00:00:00Z', status='decided'),
        )
        data = views.history(d, d.cards['c-v002'])
        self.assertEqual([c['id'] for c in data['replaced']], ['c-v001'])
        self.assertEqual([c['id'] for c in data['replaced by']], ['c-v003'])
        self.assertEqual([e['op'] for e in data['events']], ['add', 'mark'])

    def test_select_and_since(self) -> None:
        d = deck(add('c-open'), add('c-shut', status='answered'), add('c-task', kind='task'))
        self.assertEqual([c.id for c in views.select(d, None, None, False)], ['c-open', 'c-task'])
        self.assertEqual(
            [c.id for c in views.select(d, ['question'], None, True)], ['c-open', 'c-shut']
        )
        self.assertEqual([c.id for c in views.select(d, None, ['answered'], False)], ['c-shut'])
        self.assertEqual(views.since_date('2026-12-01'), '2026-12-01')
        with self.assertRaises(ValueError):
            views.since_date('last week')
