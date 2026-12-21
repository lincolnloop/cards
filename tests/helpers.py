"""A temporary home and store for each test, so no test touches the developer's own."""

import io
import json
import os
import shutil
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from typing import Any
from unittest import mock

from cards import cli

CLEARED = ('CARDS_DECK', 'CARDS_AGENT', 'CARDS_SESSION', 'CLAUDECODE', 'CLAUDE_CODE_SESSION_ID')


class CardsTestCase(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        environment = {k: v for k, v in os.environ.items() if k not in CLEARED}
        environment.update({'HOME': str(self.tmp / 'home'), 'CARDS_HOME': str(self.tmp / 'store')})
        patcher = mock.patch.dict(os.environ, environment, clear=True)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.project = self.tmp / 'project'
        self.project.mkdir()
        previous = Path.cwd()
        os.chdir(self.project)
        self.addCleanup(os.chdir, previous)

    def cards(self, *argv: str) -> tuple[int, str, str]:
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = cli.main(list(argv))
        return code, out.getvalue(), err.getvalue()

    def ok(self, *argv: str) -> str:
        code, out, err = self.cards(*argv)
        self.assertEqual(code, 0, f'cards {" ".join(argv)} failed: {err}')
        return out

    def refused(self, *argv: str) -> str:
        code, out, err = self.cards(*argv)
        self.assertEqual(code, 1, f'cards {" ".join(argv)} was not refused: {out}')
        self.assertTrue(err.startswith('cards: '), err)
        return err

    def data(self, *argv: str) -> Any:
        return json.loads(self.ok(*argv, '--json'))

    def deck(self, key: str = 'cutover', mapped: bool = True) -> None:
        self.ok('deck', 'add', key, '--title', 'The cutover')
        if mapped:
            self.ok('deck', 'map', key, str(self.project))

    def add(self, kind: str, text: str, *options: str) -> str:
        return self.data('add', kind, text, *options)[0]['card']
