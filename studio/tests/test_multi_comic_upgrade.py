"""Issue #71: one Studio home with several unrelated comics, each with its own AI conversation, upgraded once and rolled back.
Synthetic comics and small synthetic program folders only; the old and the new program are stood in for by setting the
program folder and version the product believes it runs from. No window, no browser, no Studio service."""
import contextlib, json, shutil, tempfile, unittest
from pathlib import Path
from unittest import mock
from test_story_projects import cli
from test_creator_tools import content
from test_upgrade import release
from sandwich_studio import upgrade as up, workspace as ws, doctor, actions, connection

OLD_V, NEW_V = '0.1.0-dev.1', '0.2.0-beta.1'


class MultiComicUpgrade(unittest.TestCase):
    def setUp(self):
        self.home = Path(tempfile.mkdtemp(prefix='studio home ')); self.old = self.home / 'sandwich-studio-0.1.0'; self.new = self.home / 'sandwich-studio-0.2.0'
        release(self.old, OLD_V); self.new_id = release(self.new, NEW_V)
        self.a = self.home / 'Lighthouse Comic'; cli('init', '--demo', '--project', self.a)
        self.b = self.home / 'Harbour Comic'; cli('init', '--project', self.b, '--id', 'HARBOUR_SYNTH', '--name', 'Harbour Synth')
        self.c = self.home / 'Third Comic'; cli('init', '--project', self.c, '--id', 'THIRD_SYNTH', '--name', 'Third Synth')
    def tearDown(self): shutil.rmtree(self.home, ignore_errors=True)

    @contextlib.contextmanager
    def program(self, folder, v):  # the program the agent command runs from
        with mock.patch.object(ws, 'PRODUCT_ROOT', folder), mock.patch.object(actions, 'VERSION', v), mock.patch.object(connection, 'VERSION', v): yield

    def pid(self, p): return connection.facts(p)['project_id']
    def ask(self, p, code, op='decision.list', **given): return actions.call(p, op, given, self.pid(p), code)

    def test_one_upgrade_for_the_home_and_every_conversation_is_told_what_to_do(self):
        pf = up.preflight(self.old, [self.a], self.new); self.assertIn(self.b.name, pf['comics_not_listed']); self.assertIn(self.c.name, pf['comics_not_listed'])
        self.assertTrue(any(w.startswith('COMICS_NOT_LISTED: 2 other comic(s)') for w in pf['warnings']), pf['warnings']); self.assertEqual(pf['overall'], 'READY', 'a warning, not a block')
        self.assertEqual(up.preflight(self.old, [self.a, self.b, self.c], self.new)['comics_not_listed'], [])
        with self.program(self.old, OLD_V):  # before the upgrade: a conversation per comic, each connected by the HUMAN
            codes = {p: connection.make(ws.Workspace(p)) for p in (self.a, self.b, self.c)}
            for p in codes: self.assertTrue(self.ask(p, codes[p])['ok'])
        snaps = [self.home / f'snap {k}' for k in range(3)]
        for p, s in zip((self.a, self.b, self.c), snaps): up.snapshot(p, s)
        with mock.patch.object(ws, 'PRODUCT_ROOT', self.new), mock.patch.object(doctor, 'run', lambda *x: {'overall': 'READY', 'blocking': []}):
            s = up.select(home=self.home, old=self.old, projects=[self.a, self.b, self.c], snaps=snaps, expect=self.new_id, confirm=up.confirm_phrase(NEW_V))
        self.assertEqual(s['active']['folder'], self.new.name, 'one switch for the whole home')
        for p, sn in zip((self.a, self.b, self.c), snaps): self.assertEqual(up.verify(p, sn)['overall'], 'IDENTICAL', p.name)
        before = {p: content(p) for p in codes}
        with self.program(self.old, OLD_V):  # a conversation from before, resumed: it still uses the old program folder
            for p in codes:
                for op, given in (('decision.list', {}), ('lettering.move', {'page': 'PAGE_001', 'balloon': 'X', 'state_hash': '0' * 64, 'revision': '0', 'x_pt': '1', 'y_pt': '1', 'instruction': 'move it'})):
                    with self.assertRaises(actions.ActionError) as e: self.ask(p, codes[p], op, **given)
                    m = str(e.exception); self.assertTrue(m.startswith('NOT_THE_ACTIVE_VERSION'), m)
                    for x in (self.new.name, NEW_V, str(self.new / 'scripts' / 'studio.ps1'), 'Nothing was opened or changed', 'press "Connect AI Assistant"', 'paste the message into this conversation', 'You can continue here'): self.assertIn(x, m)
                self.assertEqual(content(p), before[p], 'nothing changed through the inactive version')
            h = actions.not_active(self.home, self.new.name, NEW_V, human=True); self.assertIn('Start-Sandwich-Studio.cmd', h); self.assertNotIn('ask the HUMAN', h)
        with self.program(self.new, NEW_V):  # the same conversation, now with the new program folder but its old connection
            with self.assertRaises(connection.ConnectError) as e: self.ask(self.a, codes[self.a])
            self.assertIn('CONNECTION_VERSION_MISMATCH', str(e.exception)); self.assertIn('paste the message into this conversation: it continues', str(e.exception))
            with self.assertRaisesRegex(connection.ConnectError, 'WRONG_PROJECT'): self.ask(self.a, codes[self.b])  # never another comic
            new_a = connection.make(ws.Workspace(self.a))  # SIMULATED HUMAN: Connect Codex in the new version, for this comic only
            self.assertTrue(self.ask(self.a, new_a)['ok']); self.assertIn('If this conversation already works on this comic', connection.message(ws.Workspace(self.a), new_a))
            with self.assertRaisesRegex(connection.ConnectError, 'CONNECTION_VERSION_MISMATCH'): self.ask(self.b, codes[self.b])  # each comic reconnects on its own
            with self.assertRaisesRegex(connection.ConnectError, 'WRONG_PROJECT'): self.ask(self.b, new_a)
        self.assertEqual(content(self.b), before[self.b]); self.assertEqual(content(self.c), before[self.c])
        up.rollback(self.home, up.rollback_phrase(OLD_V))  # the same, the other way round
        with self.program(self.new, NEW_V), self.assertRaises(actions.ActionError) as e: self.ask(self.a, new_a)
        self.assertIn(str(self.old / 'scripts' / 'studio.ps1'), str(e.exception)); self.assertIn(OLD_V, str(e.exception))
        with self.program(self.old, OLD_V):
            self.assertTrue(self.ask(self.b, codes[self.b])['ok'], 'after a rollback a connection made with that version works again')
            with self.assertRaisesRegex(connection.ConnectError, 'CONNECTION_VERSION_MISMATCH'): self.ask(self.a, new_a)

    def test_direct_cli_with_connection_checks_active_version(self):
        """Issue #75: direct CLI commands with --connection must refuse an inactive program folder before opening the project."""
        from sandwich_studio import cli as cli_mod
        with self.program(self.old, OLD_V):
            code = connection.make(ws.Workspace(self.a))
        snaps = [self.home / f'snap-cli-{k}' for k in range(3)]
        for p, s in zip((self.a, self.b, self.c), snaps): up.snapshot(p, s)
        with mock.patch.object(ws, 'PRODUCT_ROOT', self.new), mock.patch.object(doctor, 'run', lambda *x: {'overall': 'READY', 'blocking': []}):
            up.select(home=self.home, old=self.old, projects=[self.a, self.b, self.c], snaps=snaps, expect=self.new_id, confirm=up.confirm_phrase(NEW_V))
        before = content(self.a)
        with self.program(self.old, OLD_V):
            # Inactive program folder with old valid connection must be refused with NOT_THE_ACTIVE_VERSION
            for argv in (
                ['work-order', 'prepare', '--project', str(self.a), '--operation', 'PAGE_LETTERING_REVIEW_NOTES', '--page', 'PAGE_001', '--connection', code],
                ['character', 'add', '--project', str(self.a), '--id', 'CHAR_TEST', '--name', 'Test', '--connection', code],
                ['project-note', '--project', str(self.a), '--connection', code],
            ):
                err = []
                with mock.patch('sys.stderr') as se:
                    se.write.side_effect = err.append
                    rc = cli_mod.main(argv)
                self.assertEqual(rc, 2, argv)
                self.assertIn('NOT_THE_ACTIVE_VERSION', ''.join(err), argv)
            self.assertEqual(content(self.a), before, 'nothing changed through inactive direct CLI')
        # Positive control: active program folder with a valid new connection succeeds
        with self.program(self.new, NEW_V):
            new_code = connection.make(ws.Workspace(self.a))
            out = []
            with mock.patch('sys.stdout') as so:
                so.write.side_effect = out.append
                rc = cli_mod.main(['character', 'add', '--project', str(self.a), '--id', 'CHAR_TEST', '--name', 'Test', '--connection', new_code])
            self.assertEqual(rc, 0, ''.join(out))
        # AGENTS.md points to workorder.* operations instead of direct CLI work-order start/submit
        agents_text = (Path(__file__).resolve().parents[1] / 'AGENTS.md').read_text(encoding='utf-8')
        self.assertNotIn('`work-order start`', agents_text)
        self.assertNotIn('`work-order show`', agents_text)
        self.assertIn('`workorder.start`', agents_text)
        self.assertIn('`workorder.validate`', agents_text)


if __name__ == '__main__': unittest.main()
