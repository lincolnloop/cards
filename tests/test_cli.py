from pathlib import Path

from .helpers import CardsTestCase


class RecordingTest(CardsTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.deck()

    def test_add_needs_only_kind_and_text(self) -> None:
        out = self.ok('add', 'question', 'Do review apps create their own queues?')
        self.assertRegex(out, r'^Added cutover#c-[0-9a-z]{4} \(question, open\)\n$')

    def test_add_with_everything(self) -> None:
        milestone = self.add('milestone', 'Readers move to the new platform.')
        card = self.add(
            'fact',
            'Purges are about 60% of all messages.',
            '--checked',
            '2026-12-07',
            '--note',
            'Bursty.',
            '--source',
            'notes 2026-12-07',
            '--evidence',
            'Datadog',
            '--link',
            f'due:{milestone}',
        )
        shown = self.data('show', card)
        self.assertEqual(shown['checked'], '2026-12-07')
        self.assertEqual(
            (shown['notes'], shown['sources'], shown['evidence']),
            (['Bursty.'], ['notes 2026-12-07'], ['Datadog']),
        )
        self.assertEqual(shown['links'][0]['id'], milestone)
        self.assertEqual(self.data('show', milestone)['linked from'][0]['id'], card)

    def test_add_refuses(self) -> None:
        self.assertIn('unknown kind', self.refused('add', 'bug', 'A bug.'))
        self.assertIn('never', self.refused('add', 'question', 'Q?', '--status', 'done'))
        self.assertIn('<link>:<card>', self.refused('add', 'task', 'T.', '--link', 'see'))
        self.assertIn('no card c-zzzz', self.refused('add', 'task', 'T.', '--link', 'see:zzzz'))
        self.assertIn('must be a date', self.refused('add', 'fact', 'F.', '--checked', 'today'))
        question = self.add('question', 'Q?')
        self.assertIn(
            'links to a milestone', self.refused('add', 'task', 'T.', '--link', f'due:{question}')
        )
        self.assertEqual(len(self.data('list', '--all')['cards']), 1)

    def test_mark_needs_a_reason_unless_settling(self) -> None:
        question = self.add('question', 'Q?')
        self.assertIn('needs a reason', self.refused('mark', question, 'deferred'))
        self.ok('mark', question, 'deferred', 'After the cutover.')
        self.assertIn('already deferred', self.refused('mark', question, 'deferred', 'Again.'))
        self.ok('mark', question, 'answered')
        self.assertIn('never', self.refused('mark', question, 'done'))
        shown = self.data('show', question)
        self.assertEqual((shown['status'], shown.get('why')), ('answered', None))

    def test_edit_note_link_unlink(self) -> None:
        a = self.add('decision', 'Keep the queues.')
        b = self.add('assumption', 'Versions match.')
        self.ok('edit', a, '--text', 'Keep the old queues.', '--date', '2026-12-10')
        self.assertIn('changes nothing', self.refused('edit', a))
        self.ok('note', a, 'Why: one less thing to move.', '--source', 'PAR-10')
        self.assertIn('adds nothing', self.refused('note', a))
        self.ok('link', a, 'rests-on', b)
        self.assertIn('already', self.refused('link', a, 'rests-on', b))
        self.ok('unlink', a, 'rests-on', b)
        self.assertIn('no rests-on link', self.refused('unlink', a, 'rests-on', b))
        shown = self.data('show', a)
        self.assertEqual(
            (shown['text'], shown['date'], shown['links']),
            ('Keep the old queues.', '2026-12-10', []),
        )
        self.assertEqual(
            [e['op'] for e in self.data('history', a)['events']],
            ['add', 'edit', 'note', 'link', 'unlink'],
        )

    def test_who_wrote_it(self) -> None:
        import os

        os.environ.update({'CLAUDECODE': '1', 'CLAUDE_CODE_SESSION_ID': 's-1'})
        card = self.add('task', 'T.')
        self.assertEqual(self.data('show', card)['by'], {'agent': 'claude-code', 'session': 's-1'})


class ReadingTest(CardsTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.deck()
        self.milestone = self.add('milestone', 'Readers move.')
        self.assumption = self.add(
            'assumption', 'Versions match.', '--link', f'due:{self.milestone}'
        )
        self.decision = self.add(
            'decision',
            'Keep the queues.',
            '--status',
            'provisional',
            '--link',
            f'rests-on:{self.assumption}',
        )
        self.requirement = self.add(
            'requirement', 'Record with one command.', '--status', 'accepted'
        )

    def test_every_view_has_text_markdown_and_json(self) -> None:
        for view in ('status', 'list', 'next', 'shaky', 'requirements', 'check'):
            with self.subTest(view):
                self.assertIn('The cutover', self.ok(view))
                self.assertTrue(self.ok(view, '--format', 'markdown').startswith('# The cutover'))
                self.assertIsInstance(self.data(view), dict)
        self.assertIn(
            'give --json or --format', self.refused('list', '--json', '--format', 'markdown')
        )

    def test_list_filters(self) -> None:
        self.assertEqual(
            [c['id'] for c in self.data('list', '--kind', 'assumption')['cards']], [self.assumption]
        )
        self.assertEqual(
            self.data('list', '--status', 'accepted')['cards'][0]['id'], self.requirement
        )
        self.assertIn('unknown kind', self.refused('list', '--kind', 'bug'))
        self.assertIn('ever', self.refused('list', '--status', 'finished'))
        self.assertEqual(len(self.data('list', '--since', 'today')['cards']), 1)
        self.assertEqual(len(self.data('list', '--all', '--since', '1d')['cards']), 4)
        self.assertIn('Versions match.', self.ok('list', '-v', '--format', 'markdown'))

    def test_views_find_the_shaky_decision(self) -> None:
        self.assertEqual(self.data('shaky')['shaky'][0]['id'], self.decision)
        self.assertEqual(self.data('next')['milestones'][0]['cards'][0]['id'], self.assumption)
        self.assertEqual(
            self.data('requirements')['no acceptance criterion'][0]['id'], self.requirement
        )
        status = self.data('status')
        self.assertEqual(status['views']['shaky'], 1)
        self.assertIn('requirements to decide', status['views'])

    def test_show_several_and_unknown(self) -> None:
        out = self.ok('show', self.decision, self.assumption)
        self.assertIn('Keep the queues.', out)
        self.assertIn('rests-on by', out)
        self.assertIn('no card c-zzzz', self.refused('show', 'zzzz'))


class ConfiguringTest(CardsTestCase):
    def test_no_deck_is_guessed(self) -> None:
        self.ok('deck', 'add', 'cutover', '--title', 'The cutover')
        err = self.refused('list')
        self.assertIn('cards deck map <key>', err)
        self.assertIn('Decks: cutover', err)
        self.assertIn('Deck: cutover', self.ok('list', '--deck', 'cutover'))

    def test_deck_commands(self) -> None:
        self.assertIn('None yet', self.ok('deck', 'list'))
        self.ok('deck', 'add', 'cutover', '--title', 'The cutover')
        self.assertIn('already exists', self.refused('deck', 'add', 'cutover', '--title', 'Again'))
        self.assertIn('no deck other', self.refused('deck', 'map', 'other'))
        self.ok('deck', 'map', 'cutover')
        self.ok('deck', 'update', 'cutover', '--title', 'The weekend cutover')
        listed = self.data('deck', 'list')
        self.assertEqual(
            (listed[0]['title'], listed[0]['folders']),
            ('The weekend cutover', [str(self.project.resolve())]),
        )
        self.ok('deck', 'unmap')
        self.assertIn('not mapped', self.refused('deck', 'unmap'))


class SkillsTest(CardsTestCase):
    def test_install_links_agents_to_one_copy(self) -> None:
        self.ok('skills', 'install', '--agent', 'claude-code')
        home = Path.home()
        shared = home / '.agents' / 'skills' / 'cards' / 'SKILL.md'
        self.assertTrue(shared.exists())
        linked = home / '.claude' / 'skills' / 'cards'
        self.assertTrue(linked.is_symlink())
        self.assertEqual((linked / 'SKILL.md').read_text(), shared.read_text())
        self.assertEqual(self.ok('skills', 'show'), shared.read_text())

    def test_install_leaves_a_foreign_directory(self) -> None:
        foreign = Path.home() / '.claude' / 'skills' / 'cards'
        foreign.mkdir(parents=True)
        (foreign / 'notes.txt').write_text('mine')
        self.assertIn('leaves it', self.refused('skills', 'install', '--agent', 'claude-code'))
