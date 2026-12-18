"""Side-by-side upgrade: version identity, read-only preflight, snapshot, verify, select, rollback, restore, project note.
Program folders are small synthetic releases; the running product stands in for the new one only where noted."""
import hashlib, json, os, shutil, subprocess, tempfile, time, unittest
from pathlib import Path
from unittest import mock
from support import PRODUCT, PY
from test_studio import Studio, Editor
from test_story_projects import cli
from test_creator_tools import tree, content
from sandwich_studio import upgrade as up, version, workspace as ws, doctor, server

CORE = ['package.json', 'package-lock.json', 'requirements.txt', 'sandwich_lettering/expressive.py', 'sandwich_lettering/engine.py', 'sandwich_lettering/qualify_faces.py']


def release(d, ver, change=None):
    """A minimal unpacked release folder with a correct manifest."""
    d = Path(d)
    for f in CORE: (d / f).parent.mkdir(parents=True, exist_ok=True); shutil.copyfile(PRODUCT / f, d / f)
    pj = json.loads((d / 'package.json').read_text(encoding='utf-8')); pj['version'] = ver; (d / 'package.json').write_text(json.dumps(pj), encoding='utf-8')
    if change: change(d)
    inv = []
    for f in sorted(p.relative_to(d).as_posix() for p in d.rglob('*') if p.is_file()): b = (d / f).read_bytes(); inv.append({'path': f, 'bytes': len(b), 'sha256': hashlib.sha256(b).hexdigest()})
    ident = hashlib.sha256(''.join(sorted(f"{x['path']}\t{x['bytes']}\t{x['sha256']}\n" for x in inv)).encode()).hexdigest()
    (d / version.MANIFEST).write_text(json.dumps({'files': inv, 'candidate_identity': {'value': ident}}), encoding='utf-8'); return ident


class Base(unittest.TestCase):
    def setUp(self):
        self.home = Path(tempfile.mkdtemp(prefix='studio home ')); self.old = self.home / 'sandwich-studio-0.1.0'; self.new = self.home / 'sandwich-studio-0.2.0'
        self.old_id = release(self.old, '0.1.0-dev.1'); self.new_id = release(self.new, '0.2.0-beta.1'); self.proj = self.home / 'My Comic'; cli('init', '--demo', '--project', self.proj)
    def tearDown(self): shutil.rmtree(self.home, ignore_errors=True)
    def pf(self, *projects, old=None): return up.preflight(old or self.old, [*(projects or [self.proj])], self.new)
    def select(self, snap, **kw):
        a = dict(home=self.home, old=self.old, projects=[self.proj], snaps=[snap], expect=self.new_id, confirm=up.confirm_phrase('0.2.0-beta.1')); a.update(kw)
        with mock.patch.object(ws, 'PRODUCT_ROOT', self.new), mock.patch.object(doctor, 'run', lambda *x: {'overall': 'READY', 'blocking': []}): return up.select(**a)


class Identity(Base):
    def test_versions_are_named_verified_and_ordered(self):
        self.assertEqual(json.loads((PRODUCT / 'package.json').read_text(encoding='utf-8'))['version'], version.VERSION); lock = json.loads((PRODUCT / 'package-lock.json').read_text(encoding='utf-8')); self.assertEqual((lock['version'], lock['packages']['']['version']), (version.VERSION, version.VERSION))
        i = version.identity(self.old); self.assertEqual((i['version'], i['identity'], i['verified']), ('0.1.0-dev.1', self.old_id, True))
        order = ['0.1.0-dev.1', '0.2.0-beta.1', '0.2.0-beta.2', '0.2.0-beta.10', '0.2.0-rc.1', '0.2.0', '0.2.1', '1.0.0']; self.assertEqual(sorted(order[::-1], key=up.vkey), order)
        for q in PRODUCT.rglob('*'):  # every file name this product ships must be acceptable in a manifest
            r = q.relative_to(PRODUCT).as_posix()
            if q.is_file() and not set(q.relative_to(PRODUCT).parts) & version.GENERATED: self.assertRegex(r, version.REL)
        f = self.new / 'requirements.txt'; f.write_bytes(f.read_bytes() + b' '); self.assertIn('FILE_CHANGED: requirements.txt', version.identity(self.new)['problems'])
        (self.old / 'sandwich_studio').mkdir(); (self.old / 'sandwich_studio' / 'extra.py').write_text('x'); self.assertFalse(version.identity(self.old)['verified'], 'a stray program file is not part of a verified release'); shutil.rmtree(self.old / 'sandwich_studio')
        for rel, data in (('PIL/__init__.py', b'x'), ('hook.pth', b'x'), ('sandwich_lettering/__pycache__/engine.cpython-312.pyc', b'\0\0\0\0\1\0\0\0' + b'\0' * 8), ('sandwich_lettering/__pycache__/other.cpython-312.pyc', b'\0' * 16), ('tools/.venv/x.py', b'x')):
            f = self.old / rel; f.parent.mkdir(parents=True, exist_ok=True); f.write_bytes(data); self.assertFalse(version.identity(self.old)['verified'], rel); f.unlink()
        import py_compile, marshal
        src = self.old / 'sandwich_lettering/engine.py'; f = Path(py_compile.compile(str(src))); self.assertTrue(version.identity(self.old)['verified'], 'real bytecode'); b = f.read_bytes(); f.write_bytes(b[:16] + marshal.dumps(compile('print(1)', 'x', 'exec'))); self.assertFalse(version.identity(self.old)['verified'], 'bytecode that is not what the source compiles to'); f.unlink()
        f = self.old / 'sandwich_lettering/node_modules/sharp/x.txt'; f.parent.mkdir(parents=True); f.write_text('x'); self.assertFalse(version.identity(self.old)['verified']); shutil.rmtree(self.old / 'sandwich_lettering/node_modules')
        f = self.old / 'sandwich_lettering/__pycache__/engine.cpython-312.pyc'; f.parent.mkdir(exist_ok=True); f.write_bytes(b'\0' * 16); self.assertTrue(version.identity(self.old)['verified'], 'ordinary bytecode cache of a listed file')

    def test_verify_package_needs_the_expected_identity_and_no_unlisted_files(self):
        c = lambda ident: subprocess.run([PY, '-m', 'sandwich_studio', 'upgrade', 'verify-package', '--package', str(self.new), '--expect-identity', ident], cwd=str(PRODUCT), capture_output=True, text=True)
        self.assertEqual(c(self.new_id).returncode, 0); self.assertIn('PACKAGE_IDENTITY_MISMATCH', c('0' * 64).stderr); (self.new / 'notes.txt').write_text('x'); self.assertIn('PACKAGE_HAS_UNLISTED_FILES', c(self.new_id).stderr)

    def test_upgrade_commands_need_only_the_standard_library(self):
        r = subprocess.run([PY, '-S', '-I', '-c', f'import sys;sys.path.insert(0,{str(PRODUCT)!r});from sandwich_studio import upgrade as u;print(u.version.VERSION if hasattr(u,"version") else u.VERSION)'], capture_output=True, text=True); self.assertEqual(r.returncode, 0, r.stderr)
        src = ''.join((PRODUCT / 'sandwich_studio' / f).read_text(encoding='utf-8') for f in ('upgrade.py', 'version.py'))
        for bad in ('urllib', 'requests', 'subprocess', 'rmtree', 'unlink', 'terminate', 'kill('): self.assertNotIn(bad, src)


class Preflight(Base):
    def test_ready_is_read_only_and_names_everything(self):
        before = tree(self.home); t = {p: p.stat().st_mtime_ns for p in self.home.rglob('*')}; r = self.pf(); self.assertEqual(r['overall'], 'READY', r['blocked'])
        self.assertEqual(tree(self.home), before); self.assertEqual({p: p.stat().st_mtime_ns for p in self.home.rglob('*')}, t)
        self.assertEqual((r['installed']['version'], r['target']['version']), ('0.1.0-dev.1', '0.2.0-beta.1')); self.assertEqual(r['projects'][0]['project_id'], 'KETTLE_LIGHTHOUSE_DEMO'); self.assertEqual(r['projects'][0]['font_qualification_renewal_needed'], [])

    def test_running_writers_block_and_are_not_stopped(self):
        st = Studio(self.proj).start()
        try:
            r = self.pf(); self.assertIn('STUDIO_OR_COMMAND_RUNNING', ' '.join(r['blocked'])); self.assertIsNone(st.proc.poll())
            self.assertIn('STUDIO_OR_COMMAND_RUNNING', self.err(lambda: up.snapshot(self.proj, self.home / 's')))
            self.assertEqual(st.http.get('/api/health')[0], 200, 'the check did not disturb the running Studio')
        finally: st.kill()
        port = __import__('support').free_port(); p = subprocess.Popen([PY, '-m', 'sandwich_lettering', '--project', str(self.proj), '--page', 'PAGE_001', '--port', str(port)], cwd=str(PRODUCT), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            for _ in range(200):
                if server._health(port): break
                time.sleep(.3)
            self.assertIn('LETTERING_EDITOR_RUNNING', ' '.join(self.pf()['blocked'])); self.assertIsNone(p.poll())
        finally: p.kill(); p.wait(30)
        self.assertEqual(self.pf()['overall'], 'READY')

    def err(self, fn):
        try: fn()
        except Exception as ex: return str(ex)
        self.fail('expected a refusal')

    def test_stale_sources_interrupted_writes_and_damage_block(self):
        def check(rel, change, code):
            f = self.proj / rel; b = f.read_bytes() if f.exists() else None; f.parent.mkdir(parents=True, exist_ok=True); change(f); r = self.pf(); self.assertEqual(r['overall'], 'BLOCKED', rel); self.assertIn(code, ' '.join(r['blocked']))
            f.write_bytes(b) if b is not None else f.unlink(); self.assertEqual(self.pf()['overall'], 'READY')
        st = Studio(self.proj).start(); st.nav('/human/open-lettering', {'page': 'PAGE_001'}); st.kill()
        add = lambda f: f.write_bytes((f.read_bytes() if f.exists() else b'') + b' ')
        src = json.loads((self.proj / 'pages/PAGE_001/INITIAL_STATE.json').read_text(encoding='utf-8'))['registration']['source']['path']
        check(src, add, 'STALE_SOURCE'); check('sources/lettering/LETTERING_STYLE.json', add, 'STALE_SOURCE'); check('sources/story/SCENE.md', add, 'STALE_SOURCE')
        check('reviews/PAGE_001/PROJECTION_PENDING.json', lambda f: f.write_text('{}'), 'INTERRUPTED_WRITE'); check('pages/PAGE_001/draft/commit.next.json', lambda f: f.write_text('{}'), 'INTERRUPTED_WRITE'); check('pages/PAGE_001/draft/history.jsonl', lambda f: f.write_text('{"base_hash": "y", "new_hash": "x"}\n'), 'DRAFT_HISTORY_INCOMPLETE'); (self.proj / 'assets' / 'mine.pending').write_text('x'); self.assertEqual(self.pf()['overall'], 'READY', 'a file of the user is not an interrupted write')
        check('reviews/PAGE_001/CURRENT.json', lambda f: f.write_text('{"hash":"x"}'), 'PAGE_NOT_READABLE')

    def test_program_and_project_locations_and_versions(self):
        inside = self.old / 'comic'; shutil.copytree(self.proj, inside); r = self.pf(inside); t = ' '.join(r['blocked']); self.assertIn('PROJECT_INSIDE_OLD_INSTALLATION', t); self.assertIn('PROJECT_INSIDE_PRODUCT', t); self.assertTrue((inside / 'sandwich-project.json').is_file(), 'nothing is moved or deleted'); shutil.rmtree(inside)
        (self.old / 'my notes.txt').write_text('keep'); r = self.pf(); self.assertEqual(r['overall'], 'READY'); self.assertIn('my notes.txt', ' '.join(r['warnings']))
        self.assertIn('TARGET_IS_NOT_NEWER', ' '.join(up.preflight(self.new, [self.proj], self.old)['blocked'])); self.assertIn('OLD_INSTALLATION_NOT_FOUND', ' '.join(self.pf(old=self.home / 'nope')['blocked'])); self.assertIn('PROJECT_NOT_FOUND', ' '.join(self.pf(self.home / 'nope')['blocked']))
        (self.old / 'helper.py').write_text('x'); self.assertIn('OLD_VERSION_NOT_VERIFIED', ' '.join(self.pf()['blocked'])); (self.old / 'helper.py').unlink(); (self.new / 'sandwich_lettering/engine.py').write_text('changed'); self.assertIn('NEW_VERSION_NOT_VERIFIED', ' '.join(self.pf()['blocked']))

    def test_changed_dependencies_and_font_qualification_are_reported_and_not_renewed(self):
        shutil.rmtree(self.new); self.new_id = release(self.new, '0.2.0-beta.1', lambda d: ((d / 'requirements.txt').write_text((d / 'requirements.txt').read_text(encoding='utf-8').replace('pillow==11.3.0', 'pillow==11.9.0'), encoding='utf-8'), (d / 'sandwich_lettering/expressive.py').write_text('# other code')))
        before = tree(self.proj); r = self.pf(); self.assertEqual(r['overall'], 'READY'); self.assertIn('pillow: 11.3.0 -> 11.9.0', r['dependency_changes']); self.assertEqual(r['projects'][0]['font_qualification_renewal_needed'], ['PAGE_001', 'PAGE_002']); self.assertEqual(tree(self.proj), before)

    def test_links_in_a_project_are_refused(self):
        if os.name != 'nt': self.skipTest('junctions are a Windows feature')
        out = self.home / 'elsewhere'; out.mkdir(); (out / 'x.txt').write_text('x'); subprocess.run(['cmd', '/c', 'mklink', '/J', str(self.proj / 'assets' / 'jump'), str(out)], capture_output=True, check=True)
        try: self.assertIn('PROJECT_CONTAINS_LINKS', ' '.join(self.pf()['blocked']))
        finally: os.rmdir(self.proj / 'assets' / 'jump')


class SwitchAndRecover(Base):
    def test_select_verify_rollback_restore(self):
        before = content(self.proj); old_tree = tree(self.old); snap = self.home / 'snap'; r = up.snapshot(self.proj, snap); self.assertEqual(content(self.proj), before); self.assertEqual(up.verify(self.proj, snap)['overall'], 'IDENTICAL')
        for kw, code in ((dict(confirm='yes'), 'CONFIRMATION_REQUIRED'), (dict(expect='0' * 64), 'IDENTITY_MISMATCH'), (dict(snaps=[]), 'ONE_SNAPSHOT_PER_PROJECT'), (dict(home=self.home.parent), 'HOME_MUST_HOLD_BOTH_VERSIONS')):
            with self.assertRaisesRegex(up.UpgradeError, code): self.select(snap, **kw)
            self.assertFalse((self.home / up.ACTIVE).exists(), 'a refused switch changes nothing')
        s = self.select(snap); self.assertEqual(s['active']['version'], '0.2.0-beta.1'); self.assertEqual(s['active']['identity'], self.new_id); self.assertEqual(up.status(self.home)['previous']['version'], '0.1.0-dev.1'); self.assertEqual(up.verify(self.proj, snap)['overall'], 'IDENTICAL'); self.assertEqual(tree(self.old), old_tree)
        self.assertNotIn(str(self.home), (self.home / up.ACTIVE).read_text(encoding='utf-8'), 'no absolute paths are stored')
        with self.assertRaisesRegex(up.UpgradeError, 'CONFIRMATION_REQUIRED'): up.rollback(self.home, 'ok')
        b = up.rollback(self.home, up.rollback_phrase('0.1.0-dev.1')); self.assertEqual(b['active']['folder'], self.old.name); self.assertEqual([h['action'] for h in up.read_active(self.home)['history']], ['SELECT', 'ROLLBACK'])
        with self.assertRaisesRegex(up.UpgradeError, 'NOT_AN_OLDER_VERSION'): up.rollback(self.home, up.rollback_phrase('0.2.0-beta.1'))
        for bad in ('.. ', '..', 'a\\b', 'a/b', ''):
            a = up.read_active(self.home); good = (self.home / up.ACTIVE).read_bytes(); a['active']['folder'] = bad; (self.home / up.ACTIVE).write_text(json.dumps(a)); self.assertRaises(up.UpgradeError, up.status, self.home); (self.home / up.ACTIVE).write_bytes(good)
        for bad in (self.old / 's', self.proj / 'assets' / 's'): self.assertRaisesRegex(up.UpgradeError, 'DESTINATION_OVERLAPS', up.snapshot, self.proj, bad) if bad.parent == self.proj / 'assets' else None
        evil = self.home / 'evil'; shutil.copytree(snap, evil); m = json.loads((evil / 'SNAPSHOT.json').read_text(encoding='utf-8')); m['dirs'].append('../ESCAPED'); m['digest'] = ws.digest({'files': m['files'], 'dirs': m['dirs'], 'project_id': m['project_id']}); (evil / 'SNAPSHOT.json').write_text(json.dumps(m), encoding='utf-8'); self.assertRaisesRegex(up.UpgradeError, 'SNAPSHOT_CORRUPT', up.restore, evil, self.home / 'e2')
        self.assertEqual(up.restore(snap, self.home / 'restored')['files'], r['files']); self.assertEqual(content(self.home / 'restored'), before); ws.Workspace(self.home / 'restored')
        for fn in (lambda: up.restore(snap, self.home / 'restored'), lambda: up.snapshot(self.proj, snap), lambda: up.snapshot(self.proj, self.proj / 'inner')):
            with self.assertRaises(up.UpgradeError): fn()
        (snap / 'project' / 'sandwich-project.json').write_text('{}')
        with self.assertRaisesRegex(up.UpgradeError, 'SNAPSHOT_CORRUPT'): up.verify(self.proj, snap)

    def test_failed_or_interrupted_switch_keeps_the_old_version_and_the_project(self):
        snap = self.home / 'snap'; up.snapshot(self.proj, snap); self.select(snap); up.rollback(self.home, up.rollback_phrase('0.1.0-dev.1')); active = (self.home / up.ACTIVE).read_bytes(); before = content(self.proj)
        with mock.patch.object(up.os, 'replace', side_effect=OSError('simulated power loss')), self.assertRaises(OSError): self.select(snap)
        self.assertEqual((self.home / up.ACTIVE).read_bytes(), active); self.assertEqual(content(self.proj), before)
        with mock.patch.object(ws, 'PRODUCT_ROOT', self.new), mock.patch.object(doctor, 'run', lambda *x: {'overall': 'BLOCKED', 'blocking': ['python package pillow']}), self.assertRaisesRegex(up.UpgradeError, 'NEW_VERSION_NOT_READY'): up.select(self.home, self.old, [self.proj], [snap], self.new_id, up.confirm_phrase('0.2.0-beta.1'))
        self.assertEqual((self.home / up.ACTIVE).read_bytes(), active); (self.proj / 'note.txt').write_text('new')
        with self.assertRaisesRegex(up.UpgradeError, 'SNAPSHOT_NOT_CURRENT'): self.select(snap)
        self.assertEqual(up.verify(self.proj, snap)['overall'], 'EXPECTED_PROJECT_CONTENT_CHANGE'); (self.proj / 'note.txt').unlink()
        self.assertEqual(self.select(snap)['active']['version'], '0.2.0-beta.1', 'the same switch can be repeated after the cause is gone')
        (self.home / up.ACTIVE).write_text('{broken')
        with self.assertRaisesRegex(up.UpgradeError, 'ACTIVE_STUDIO_FILE_DAMAGED'): up.status(self.home)

    def test_interrupted_snapshot_is_never_a_snapshot(self):
        with mock.patch.object(up.shutil, 'copy2', side_effect=OSError('disk full')), self.assertRaises(OSError): up.snapshot(self.proj, self.home / 'snap')
        self.assertFalse((self.home / 'snap').exists()); self.assertEqual(self.pf()['overall'], 'READY')
        with self.assertRaisesRegex(up.UpgradeError, 'INCOMPLETE_SNAPSHOT_EXISTS'): up.snapshot(self.proj, self.home / 'snap')

    def test_verify_tells_new_work_from_damage(self):
        snap = self.home / 'snap'; up.snapshot(self.proj, snap); st = Studio(self.proj).start()
        try:
            st.nav('/human/open-lettering', {'page': 'PAGE_001'}); ed = Editor(st.editor_port); s = ed.state(); b = s['state']['balloons'][0]; ed.command({'operation': 'MOVE', 'balloon_id': b['id'], 'origin_micropt': [b['origin_micropt'][0] + 1000000, b['origin_micropt'][1]], 'base_hash': s['head']['hash'], 'revision': s['head']['revision']}); ed.command({'operation': 'EXPORT'})
        finally: st.kill()
        self.assertEqual(up.verify(self.proj, snap)['overall'], 'EXPECTED_PROJECT_CONTENT_CHANGE')
        r = subprocess.run([PY, '-m', 'sandwich_lettering.qualify_faces', '--project', str(self.proj), '--page', 'PAGE_001', '--replace'], cwd=str(PRODUCT), capture_output=True, text=True); self.assertEqual(r.returncode, 0, r.stderr)
        v = up.verify(self.proj, snap); self.assertEqual(v['overall'], 'EXPECTED_PROJECT_CONTENT_CHANGE', v)
        hp = self.proj / 'pages/PAGE_001/draft/head.json'; good = hp.read_bytes(); h = json.loads(good); hp.write_text(json.dumps({**h, 'revision': 0, 'undo': []})); self.assertEqual(up.verify(self.proj, snap)['overall'], 'INTEGRITY_OR_MIGRATION_FAILURE', 'a draft that moved back is not new work'); hp.write_bytes(good)
        (self.proj / 'selected').mkdir(); (self.proj / 'selected' / 'PAGE_001.png').write_bytes(b'x'); self.assertEqual(up.verify(self.proj, snap)['overall'], 'INTEGRITY_OR_MIGRATION_FAILURE'); shutil.rmtree(self.proj / 'selected')
        f = self.proj / 'sources/story/SCENE.md'; f.write_bytes(f.read_bytes() + b'x'); self.assertEqual(up.verify(self.proj, snap)['overall'], 'INTEGRITY_OR_MIGRATION_FAILURE')

    def test_start_script_starts_only_the_recorded_version(self):
        if os.name != 'nt': self.skipTest('PowerShell script')
        run = lambda: subprocess.run(['powershell', '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', str(PRODUCT / 'scripts/start-studio.ps1'), '-Project', str(self.proj), '-StudioHome', str(self.home)], capture_output=True, text=True)
        self.assertIn('NO_ACTIVE_VERSION_RECORDED', run().stdout); (self.home / up.ACTIVE).write_text(json.dumps({'active': {'folder': '..\\evil'}})); self.assertIn('ACTIVE_STUDIO_FILE_DAMAGED', run().stdout)
        (self.home / up.ACTIVE).write_text(json.dumps({'active': {'folder': self.old.name}})); self.assertIn('ACTIVE_VERSION_NOT_INSTALLED', run().stdout)


class ProjectNote(Base):
    def test_note_is_created_once_and_never_overwrites(self):
        (self.proj / 'SANDWICH-STUDIO.md').unlink(); (self.proj / 'AGENTS.md').write_text('mine', encoding='utf-8'); out, _ = cli('project-note', '--project', self.proj, '--create-agents'); self.assertEqual((out['created'], out['kept']), (['SANDWICH-STUDIO.md'], ['AGENTS.md'])); self.assertEqual((self.proj / 'AGENTS.md').read_text(encoding='utf-8'), 'mine')
        t = (self.proj / 'SANDWICH-STUDIO.md').read_text(encoding='utf-8'); self.assertNotIn(str(self.home), t); self.assertIn('KETTLE_LIGHTHOUSE_DEMO', t); (self.proj / 'SANDWICH-STUDIO.md').write_text('edited', encoding='utf-8')
        out, _ = cli('project-note', '--project', self.proj); self.assertEqual(out['kept'], ['SANDWICH-STUDIO.md']); self.assertEqual((self.proj / 'SANDWICH-STUDIO.md').read_text(encoding='utf-8'), 'edited'); ws.Workspace(self.proj)


class CloseStudiosForUpgrade(Base):
    def test_close_studios_closes_clean_refuses_dirty_and_respects_cancel(self):
        import http.client
        proj2 = self.home / 'second-comic'
        cli('init', '--demo', '--project', proj2, '--id', 'SECOND_COMIC', '--name', 'Second Comic')
        s1 = Studio(self.proj).start()
        s2 = Studio(proj2).start()
        try:
            # Verify /api/status works and reports clean initially
            code, st1 = s1.http.get('/api/status')
            self.assertEqual(code, 200)
            self.assertEqual(st1['project_id'], 'KETTLE_LIGHTHOUSE_DEMO')
            self.assertFalse(st1['dirty_tab'])
            # Mark s2 tab dirty via /human/tab-status
            s2.nav('/human/tab-status', {'tab_id': 'tab-a', 'dirty': True, 'view': 'story', 'tasks': 0})
            _, st2 = s2.http.get('/api/status')
            self.assertTrue(st2['dirty_tab'])
            self.assertEqual(st2['dirty_views'], ['story'])
            # Unauthorized /agent/upgrade-close is refused with 403
            c = http.client.HTTPConnection('127.0.0.1', s1.port, timeout=4)
            try:
                c.request('POST', '/agent/upgrade-close', b'{}', {'Host': f'127.0.0.1:{s1.port}', 'X-Agent': 'wrong', 'Content-Type': 'application/json', 'Content-Length': '2'})
                r = c.getresponse(); r.read()
                self.assertEqual(r.status, 403)
            finally: c.close()
            # Cancel in confirmation dialog closes nothing
            with self.assertRaisesRegex(ValueError, 'HUMAN_CANCELLED'):
                up.close_studios(self.home, ask=lambda lines: (_ for _ in ()).throw(ValueError('HUMAN_CANCELLED')))
            self.assertEqual(s1.http.get('/api/status')[1]['project_id'], 'KETTLE_LIGHTHOUSE_DEMO')
            self.assertEqual(s2.http.get('/api/status')[1]['project_id'], 'SECOND_COMIC')
            # Confirm closes ONLY the clean Studio (s1) and refuses dirty Studio (s2) by name
            asked = []
            res = up.close_studios(self.home, ask=lambda lines: asked.append(list(lines)))
            self.assertTrue(res['confirmed'])
            self.assertEqual(len(asked), 1)
            joined = '\n'.join(asked[0])
            self.assertIn('KETTLE_LIGHTHOUSE_DEMO', joined)
            self.assertIn('SECOND_COMIC', joined)
            self.assertIn('does not switch versions', joined)
            self.assertEqual([x['project_id'] for x in res['closed']], ['KETTLE_LIGHTHOUSE_DEMO'], res)
            self.assertEqual([x['project_id'] for x in res['refused']], ['SECOND_COMIC'])
            self.assertIn('unsaved edits', res['refused'][0]['reason'])
            self.assertEqual([x['project_id'] for x in res['still_blocking']], ['SECOND_COMIC'])
            # Clean up s2 dirty flag -> now s2 can close cleanly too
            s2.nav('/human/tab-status', {'tab_id': 'tab-a', 'dirty': False, 'view': 'story', 'tasks': 0})
            res2 = up.close_studios(self.home, ask=lambda lines: None)
            self.assertEqual([x['project_id'] for x in res2['closed']], ['SECOND_COMIC'])
            self.assertEqual(res2['still_blocking'], [])
        finally:
            s1.kill(); s2.kill()


if __name__ == '__main__': unittest.main()
