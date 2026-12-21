import json
import re
from pathlib import Path
from unittest import mock

from .helpers import CardsTestCase


def embedded(html: str) -> dict:
    found = re.search(r'<script type="application/json" id="data">(.*?)</script>', html, re.S)
    assert found, 'no data in the page'
    return json.loads(found.group(1))


class HtmlTest(CardsTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.deck()
        self.milestone = self.add('milestone', 'Readers move.')
        self.assumption = self.add('assumption', 'Versions match.')
        self.decision = self.add(
            'decision',
            'Keep the queue </script><script>alert(1)</script> as it is.',
            '--status',
            'decided',
            '--link',
            f'rests-on:{self.assumption}',
        )
        self.task = self.add('task', 'Check the versions.', '--link', f'due:{self.milestone}')

    def test_writes_a_page_with_every_card_and_the_views(self) -> None:
        out = self.tmp / 'out' / 'deck.html'
        out.parent.mkdir()
        self.assertIn('Wrote 4 cards of cutover to', self.ok('html', str(out)))
        data = embedded(out.read_text())
        self.assertEqual(data['deck'], 'cutover')
        self.assertEqual(
            {c['id'] for c in data['cards']},
            {self.milestone, self.assumption, self.decision, self.task},
        )
        task = next(c for c in data['cards'] if c['id'] == self.task)
        self.assertEqual(task['due'], self.milestone)
        assumption = next(c for c in data['cards'] if c['id'] == self.assumption)
        self.assertEqual(assumption['linked from'], [['rests-on', self.decision]])
        self.assertEqual(data['next']['milestones'][0]['cards'], [self.task])
        self.assertEqual(data['shaky'][0]['id'], self.decision)
        self.assertEqual(data['shaky'][0]['rests on'][0]['id'], self.assumption)
        self.assertIn('<title>The cutover</title>', out.read_text())

    def test_card_text_cannot_close_the_script(self) -> None:
        html = self.ok('html', '-')
        self.assertEqual(html.count('</script>'), 2)
        decision = next(c for c in embedded(html)['cards'] if c['id'] == self.decision)
        self.assertIn('</script><script>', decision['text'])

    def test_lists_are_always_present(self) -> None:
        card = next(c for c in embedded(self.ok('html', '-'))['cards'] if c['id'] == self.task)
        self.assertEqual((card['notes'], card['sources'], card['evidence']), ([], [], []))

    def test_refuses(self) -> None:
        self.assertIn('is a folder', self.refused('html', str(self.tmp)))
        self.assertIn('no folder', self.refused('html', str(self.tmp / 'missing' / 'deck.html')))
        with mock.patch('cards.cli._terminal', return_value=True):
            self.assertIn('give a file', self.refused('html'))
        self.assertIn('no deck other', self.refused('html', '-', '--deck', 'other'))

    def test_page_template_has_its_placeholder(self) -> None:
        from cards import page

        template = (Path(page.__file__).parent / 'page.html').read_text()
        self.assertEqual(template.count(page.PLACEHOLDER), 1)
