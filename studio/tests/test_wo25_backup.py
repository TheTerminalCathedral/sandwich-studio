"""Project backup and restore (WO25 section 2): make, inspect, restore, import, with real files in temporary folders.
The project with real SELECTED and FINAL records comes from the shared fixture wo25_fixture (built from the product's
own demo and example inside the system temporary folder). Nothing outside the product folder and the system temporary
folder is read or written. Restoring projects made by older Studio versions is checked by a lab qualification script,
not by this product test, because those projects are not part of the product."""
import argparse, contextlib, hashlib, io, json, os, shutil, stat, subprocess, sys, tempfile, time, unittest, warnings, zipfile
from pathlib import Path
from unittest import mock
from support import PRODUCT, PY
from sandwich_studio import backup as bk, upgrade as up, workspace as ws, server, project_init
from sandwich_studio.approvals import Approvals
from wo25_fixture import project_with_decisions, facts

UNICODE = chr(0xc6) + 'r' + chr(0xf8) + ' ' + chr(0x2713) + ' ' + chr(0x6f2b) + chr(0x753b)  # three letters, a check mark, two CJK letters
ODD = "it's $ & % ! " + UNICODE
FIX = None


def setUpModule():
    global FIX
    FIX = Path(tempfile.mkdtemp(prefix='wo25 fixtures '))
    project_init.skeleton(FIX / 'small', 'SMALL_COMIC', 'Small comic')
    (FIX / 'small' / 'sources' / 'empty folder').mkdir()
    FIX_ZIP['small'] = bk.make(FIX / 'small', FIX / 'small.zip')['backup']


def tearDownModule():
    if FIX: remove_own(FIX, 'wo25 fixtures ')


def remove_own(path, prefix):
    """Delete a folder this test made: only a direct child of the system temporary folder whose name has our prefix."""
    path = Path(path)
    if not (path.name.startswith(prefix) and path.is_dir() and os.path.samefile(path.parent, tempfile.gettempdir())): raise AssertionError(f'not a folder this test made: {path}')
    shutil.rmtree(path, ignore_errors=True)


FIX_ZIP = {}


def state(root):
    """Every file and folder below root with bytes and modification time."""
    root = Path(root); out = {}
    for p in sorted(root.rglob('*')):
        st = p.stat(); out[p.relative_to(root).as_posix()] = (hashlib.sha256(p.read_bytes()).hexdigest() if p.is_file() else 'DIR', st.st_mtime_ns)
    return out


def file_state(p): p = Path(p); return hashlib.sha256(p.read_bytes()).hexdigest(), p.stat().st_mtime_ns, p.stat().st_size


def durable(root):
    """Durable files with their mtimes (the lease may make cache/STUDIO_WRITER.lock)."""
    files, dirs, links = up.content(root)
    return files, [d for d in dirs if d != 'cache' and not d.startswith('cache/')], {r: (Path(root) / r).stat().st_mtime_ns for r in files}


def entries(zip_path):
    with zipfile.ZipFile(zip_path) as z: return [(i, z.read(i)) for i in z.infolist()]


def rezip(src, dst, change=None, add=(), drop=(), manifest=None, digest=True, info=None):
    """A copy of a backup with some entries changed. `manifest(m)` edits the manifest; the digest is then made again."""
    with zipfile.ZipFile(dst, 'w', zipfile.ZIP_DEFLATED) as out, warnings.catch_warnings():
        warnings.simplefilter('ignore')  # a duplicate name is made on purpose
        for i, b in entries(src):
            if i.filename in drop: continue
            if i.filename == bk.MANIFEST and manifest:
                m = json.loads(b); manifest(m)
                if digest: m['digest'] = ws.digest({'files': m['files'], 'dirs': m['dirs'], 'project_id': m['project_id']})
                b = json.dumps(m).encode()
            if change and i.filename in change: b = change[i.filename]
            out.writestr(bk.zip_info(i.filename), b)
        for name, b in add:
            zi = bk.zip_info('x', 0); zi.filename = name; zi.orig_filename = name
            if info: info(zi)
            out.writestr(zi, b)
    return dst


def encrypted(z, name):
    """Set the encryption flag of one entry in the stored bytes (zipfile clears it when it writes)."""
    raw = bytearray(Path(z).read_bytes()); n = name.encode()
    for sig, at in ((b'PK', 6), (b'PK', 8)):
        k = 0
        while True:
            k = raw.find(sig, k)
            if k < 0: break
            off = 30 if sig == b'PK' else 46
            if raw[k + off:k + off + len(n)] == n: raw[k + at] |= 1
            k += 4
    Path(z).write_bytes(bytes(raw)); return z


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix='wo25 test ')); self.home = self.tmp / 'home'; self.home.mkdir()
    def tearDown(self): remove_own(self.tmp, 'wo25 test ')
    def copy(self, name, to=None):
        d = to or self.home / name; shutil.copytree(FIX / name, d); return d
    def decided(self, to):
        """The fixture project with real SELECTED and FINAL records, moved from its own temporary folder to `to`."""
        p = project_with_decisions(name=Path(to).name); own = p.parent
        self.assertEqual(sorted(x.name for x in own.iterdir()), [p.name]); shutil.move(str(p), str(to))
        remove_own(own, 'wo25 project '); return Path(to)
    def code(self, fn, *a, **k):
        with self.assertRaises(bk.BackupError) as c: fn(*a, **k)
        msg = str(c.exception); self.assertRegex(msg, r'^[A-Z_]+: '); return msg.split(':')[0], msg
    def assertSameProject(self, a, b):
        fa, da, _ = up.content(a); fb, db, _ = up.content(b)
        self.assertEqual(fa, fb); self.assertEqual(sorted(x for x in da if not x.startswith('cache/')), sorted(x for x in db if not x.startswith('cache/')))
    def assertDecisions(self, a, b):
        A, B = Approvals(ws.Workspace(a)), Approvals(ws.Workspace(b)); pages = ws.Workspace(a).page_ids()
        for p in pages:
            self.assertEqual(A.history(p), B.history(p)); self.assertEqual(A.final_history(p), B.final_history(p))
        return {p: (len(B.history(p)), len(B.final_history(p))) for p in pages}


class RoundTrip(Base):
    def test_make_and_restore_keep_content_and_decisions(self):
        src = self.decided(self.home / 'Kettle'); before = durable(src); want = facts(src)
        r = bk.make(src, home=self.home)
        self.assertEqual(durable(src), before, 'make changes nothing durable in the project')
        self.assertEqual(Path(r['backup']).parent, self.home / bk.BACKUPS); self.assertRegex(Path(r['backup']).name, r'^The Kettle Lighthouse \d{4}-\d\d-\d\d \d{4}\.zip$')
        z0 = file_state(r['backup']); i = bk.inspect(r['backup'], self.home)
        self.assertEqual((i['project_id'], i['files'], i['selected_pages'], i['final_pages']), ('KETTLE_LIGHTHOUSE_DEMO', r['files'], 2, 1))
        self.assertEqual(i['collisions']['same_project_id_in'], ['Kettle']); self.assertIn('cache/', i['excluded'])
        with zipfile.ZipFile(r['backup']) as z:
            names = z.namelist(); self.assertEqual(names[:-1], sorted(names[:-1])); self.assertEqual(names[-1], bk.MANIFEST)
            self.assertTrue(all(x.date_time == bk.FIXED_DATE and x.compress_type == zipfile.ZIP_DEFLATED for x in z.infolist()))
            self.assertFalse([n for n in names if '/cache/' in n or n.endswith(('FACE_CATALOG.json', 'SERVICE_SESSION.json', 'WRITER.lock'))])
        far = self.tmp / ('machine two ' + ODD) / ('deeper' * 12) / UNICODE; far.mkdir(parents=True)
        c, _ = self.code(bk.restore, r['backup'], far, folder='Restored ' + ODD); self.assertEqual(c, 'DESTINATION_PATH_TOO_LONG'); self.assertEqual(list(far.iterdir()), [])
        other = self.tmp / ('m2 ' + ODD) / UNICODE; other.mkdir(parents=True)
        out = bk.restore(r['backup'], other, folder='R ' + ODD)
        self.assertEqual(out['restored_to'], 'R ' + ODD); dst = other / out['restored_to']
        self.assertSameProject(src, dst); self.assertTrue((dst / 'cache').is_dir()); self.assertFalse((dst / bk.MARKER).exists())
        chains = self.assertDecisions(src, dst); self.assertEqual(chains, {'PAGE_001': (1, 1), 'PAGE_002': (1, 0)}); self.assertEqual(facts(dst), want)
        self.assertEqual((want['pages']['PAGE_001']['final'], want['pages']['PAGE_002']['selected']), ('FINAL_APPOINTED', 'HUMAN_REVIEW_APPROVED'))
        records = sorted(p.relative_to(src).as_posix() for d in ('selected', 'final') for p in (src / d).rglob('*') if p.is_file())
        self.assertEqual(records, ['final/PAGE_001.png', 'final/PAGE_001_FINAL_RECORD.md', 'selected/PAGE_001.png', 'selected/PAGE_001_SELECTION_RECORD.md', 'selected/PAGE_002.png', 'selected/PAGE_002_SELECTION_RECORD.md'])
        for rel in records: self.assertEqual((src / rel).read_bytes(), (dst / rel).read_bytes(), rel)
        blocked, _ = up.inspect(dst); self.assertEqual(blocked, [])
        self.assertEqual(file_state(r['backup']), z0, 'restore never changes the backup'); self.assertEqual(sorted(x.name for x in other.iterdir()), [out['restored_to']])

    def test_empty_folders_and_stale_locks(self):
        src = self.copy('small', self.tmp / 'small'); (src / 'cache' / 'STUDIO_WRITER.lock').write_bytes(b''); (src / 'cache' / 'leftover.tmp').write_bytes(b'x')
        r = bk.make(src, self.tmp / 'b.zip')  # a lock file nobody holds is not a writer
        with zipfile.ZipFile(r['backup']) as z: names = z.namelist(); m = json.loads(z.read(bk.MANIFEST))
        self.assertNotIn('project/cache/STUDIO_WRITER.lock', names); self.assertIn('sources/empty folder', m['dirs']); self.assertIn('cache', m['dirs'])
        out = bk.restore(r['backup'], self.home, folder='back'); self.assertTrue((self.home / 'back' / 'sources' / 'empty folder').is_dir()); self.assertFalse((self.home / 'back' / 'cache' / 'STUDIO_WRITER.lock').exists())

    def test_dest_rules(self):
        src = self.copy('small'); z = self.tmp / 'x.zip'; z.write_bytes(b'keep')
        c, msg = self.code(bk.make, src, z); self.assertEqual(c, 'DESTINATION_EXISTS'); self.assertIn('x (2).zip', msg); self.assertEqual(z.read_bytes(), b'keep')
        self.assertEqual(self.code(bk.make, src, src / 'inside.zip')[0], 'DESTINATION_INSIDE_PROJECT')
        self.assertEqual(self.code(bk.make, src, self.tmp / 'missing' / 'a.zip')[0], 'DESTINATION_PARENT_MISSING')
        (self.tmp / 'y.zip.incomplete').write_bytes(b''); self.assertEqual(self.code(bk.make, src, self.tmp / 'y.zip')[0], 'INCOMPLETE_BACKUP_EXISTS')
        a = bk.make(src, home=self.home); b = bk.make(src, home=self.home); self.assertNotEqual(a['backup'], b['backup']); self.assertTrue(Path(b['backup']).name.endswith(').zip'), b['backup'])

    def test_cli(self):
        src = self.copy('small'); ap = argparse.ArgumentParser(); sub = ap.add_subparsers(dest='cmd', required=True); bk.register(sub)
        def call(*argv):
            o, e = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(o), contextlib.redirect_stderr(e): rc = bk.run(ap.parse_args(list(map(str, argv))))
            return rc, o.getvalue(), e.getvalue()
        rc, o, _ = call('backup', 'make', '--project', src, '--to', self.tmp / 'c.zip'); self.assertEqual(rc, 0); self.assertEqual(json.loads(o)['project_id'], 'SMALL_COMIC')
        rc, o, _ = call('backup', 'inspect', '--file', self.tmp / 'c.zip', '--home', self.home); self.assertEqual((rc, json.loads(o)['collisions']['same_project_id_in']), (0, ['small']))
        rc, o, e = call('backup', 'restore', '--file', self.tmp / 'c.zip', '--home', self.home); self.assertEqual(rc, 2); self.assertIn('PROJECT_ID_IN_USE', e)
        rc, o, _ = call('backup', 'restore', '--file', self.tmp / 'c.zip', '--home', self.home, '--keep-both'); self.assertEqual((rc, json.loads(o)['restored_to']), (0, 'Small comic'))
        rc, o, _ = call('import', '--from', src, '--home', self.home); self.assertEqual((rc, json.loads(o)['imported']), (0, False))

    def test_comic_folder_names(self):
        for n in ('.x.restoring-ab12cd34', '.import-1.zip', 'Sandwich backups', 'sandwich BACKUPS', 'Sandwich handoffs', 'Sandwich feedback', ''): self.assertFalse(bk.is_comic_folder_name(n), n)
        for n in ('My Comic', UNICODE, 'Sandwich backups 2'): self.assertTrue(bk.is_comic_folder_name(n), n)


class Writers(Base):
    def test_running_writer_refuses_and_studio_backup_works(self):
        src = self.copy('small')
        p = subprocess.Popen([PY, '-c', 'import sys,time;sys.path.insert(0,sys.argv[1]);from sandwich_studio import server,workspace as ws;server.take_writer_lease(ws.Workspace(sys.argv[2]));print("held",flush=True);time.sleep(60)', str(PRODUCT), str(src)], cwd=str(PRODUCT), stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        try:
            self.assertEqual(p.stdout.readline().strip(), 'held', p.stderr.read() if p.poll() is not None else '')
            c, msg = self.code(bk.make, src, self.tmp / 'a.zip'); self.assertEqual(c, 'STUDIO_OR_COMMAND_RUNNING'); self.assertFalse((self.tmp / 'a.zip').exists()); self.assertFalse((self.tmp / 'a.zip.incomplete').exists())
            (self.home / 'x').mkdir(); self.assertEqual(self.code(bk.import_folder, src, self.home / 'x')[0], 'STUDIO_OR_COMMAND_RUNNING')
            self.assertEqual([x.name for x in (self.home / 'x').iterdir()], [], 'no temporary ZIP is left')
        finally: p.kill(); p.wait(); p.stdout.close(); p.stderr.close()
        self.assertEqual(self.code(bk.make, src, self.tmp / 'b.zip', in_studio=True)[0], 'STUDIO_LEASE_NOT_HELD')
        server.take_writer_lease(ws.Workspace(src))  # as the running Studio holds it
        try:
            self.assertEqual(self.code(bk.make, src, self.tmp / 'c.zip')[0], 'STUDIO_OR_COMMAND_RUNNING', 'a command beside the Studio is refused')
            r = bk.make(src, self.tmp / 'd.zip', in_studio=True); self.assertIsNotNone(server.LEASE, 'the Studio keeps its lease'); self.assertEqual(r['files'], len(up.content(src)[0]))
        finally: server.LEASE.close(); server.LEASE = None

    def test_interrupted_write_and_links_refuse(self):
        src = self.copy('small'); (src / 'cache' / 'PROJECT_COMMIT.next.json').write_text('{}', encoding='utf-8')
        self.assertEqual(self.code(bk.make, src, self.tmp / 'a.zip')[0], 'INTERRUPTED_WRITE'); (src / 'cache' / 'PROJECT_COMMIT.next.json').unlink()
        try: os.symlink(src / 'sandwich-project.json', src / 'sources' / 'link.json')
        except OSError:  # symbolic links need a privilege; a junction does not
            r = subprocess.run(['cmd', '/c', 'mklink', '/J', str(src / 'sources' / 'joined'), str(self.tmp)], capture_output=True)
            if r.returncode: self.skipTest('neither a link nor a junction can be made here')
        self.assertEqual(self.code(bk.make, src, self.tmp / 'a.zip')[0], 'PROJECT_CONTAINS_LINKS')

    def test_change_during_backup_refuses(self):
        src = self.copy('small'); real = up.content
        def changing(root):
            (Path(root) / 'sources' / 'new.md').write_text('new', encoding='utf-8'); return real(root)
        with mock.patch.object(up, 'content', changing): self.assertEqual(self.code(bk.make, src, self.tmp / 'a.zip')[0], 'PROJECT_CHANGED_DURING_BACKUP')
        self.assertFalse((self.tmp / 'a.zip').exists()); self.assertFalse((self.tmp / 'a.zip.incomplete').exists())


class UnsafeZips(Base):
    def good(self): z = self.tmp / 'good.zip'; shutil.copyfile(FIX_ZIP['small'], z); return z
    def refused(self, z, want):
        before = file_state(z); c, msg = self.code(bk.inspect, z); self.assertEqual(c, want, msg)
        c2, _ = self.code(bk.restore, z, self.home); self.assertEqual(c2, want)
        self.assertEqual(list(self.home.iterdir()), [], 'nothing is left in the home folder'); self.assertEqual(file_state(z), before, 'the backup is never changed'); return msg

    def test_not_a_zip_truncated_and_crc(self):
        z = self.tmp / 'n.zip'; z.write_bytes(b'not a zip at all' * 100); self.refused(z, 'BACKUP_NOT_READABLE')
        b = Path(FIX_ZIP['small']).read_bytes()
        for cut in (len(b) // 2, len(b) - 10, 30):
            z = self.tmp / f't{cut}.zip'; z.write_bytes(b[:cut]); self.refused(z, 'BACKUP_NOT_READABLE')
        z = self.tmp / 'crc.zip'; data = b'stored text for a damaged copy ' * 200
        with zipfile.ZipFile(z, 'w') as out:
            for i, x in entries(rezip(FIX_ZIP['small'], self.tmp / 'r.zip', add=[('project/sources/note.txt', data)], manifest=lambda m: m['files'].update({'sources/note.txt': {'sha256': hashlib.sha256(data).hexdigest(), 'bytes': len(data)}}))):
                zi = bk.zip_info(i.filename); zi.compress_type = zipfile.ZIP_STORED; out.writestr(zi, x)
        self.assertEqual(bk.inspect(z)['files'], 1 + bk.inspect(FIX_ZIP['small'])['files'])
        raw = bytearray(z.read_bytes()); k = raw.index(data); raw[k + 5] ^= 0x01; z.write_bytes(bytes(raw)); self.assertIn('CRC', self.refused(z, 'BACKUP_NOT_READABLE'))

    def test_manifest_must_equal_entries(self):
        g = self.good(); f = 'project/sources/story/SCENE.md'
        self.refused(rezip(g, self.tmp / 'miss.zip', drop=[f]), 'BACKUP_UNSAFE')
        self.refused(rezip(g, self.tmp / 'extra.zip', add=[('project/sources/extra.txt', b'x')]), 'BACKUP_UNSAFE')
        self.refused(rezip(g, self.tmp / 'nomanifest.zip', drop=[bk.MANIFEST]), 'BACKUP_FORMAT')
        n = len(dict((i.filename, b) for i, b in entries(g))[f])
        self.refused(rezip(g, self.tmp / 'bytes.zip', change={f: b'#' * n}), 'BACKUP_FORMAT')  # same size, other bytes: CRC is right, sha256 is not
        self.refused(rezip(g, self.tmp / 'size.zip', change={f: b'#'}), 'BACKUP_FORMAT')

    def test_manifest_form_and_version(self):
        g = self.good()
        self.refused(rezip(g, self.tmp / 'schema.zip', manifest=lambda m: m.update(schema='SANDWICH_PROJECT_BACKUP/v9')), 'BACKUP_FORMAT')
        self.refused(rezip(g, self.tmp / 'digest.zip', manifest=lambda m: m.update(digest='0' * 64), digest=False), 'BACKUP_FORMAT')
        self.refused(rezip(g, self.tmp / 'id.zip', manifest=lambda m: m.update(project_id='OTHER_COMIC')), 'BACKUP_FORMAT')
        self.refused(rezip(g, self.tmp / 'files.zip', manifest=lambda m: m.update(files=[])), 'BACKUP_FORMAT')
        self.refused(rezip(g, self.tmp / 'ver.zip', manifest=lambda m: m.update(made_by_version='not a version')), 'BACKUP_FORMAT')
        msg = self.refused(rezip(g, self.tmp / 'newer.zip', manifest=lambda m: m.update(made_by_version='9.0.0')), 'BACKUP_FROM_NEWER_VERSION'); self.assertIn('9.0.0', msg)
        self.assertEqual(bk.inspect(rezip(g, self.tmp / 'older.zip', manifest=lambda m: m.update(made_by_version='0.1.0')))['made_by_version'], '0.1.0')
        self.refused(rezip(g, self.tmp / 'baddir.zip', manifest=lambda m: m['dirs'].append('../out')), 'BACKUP_UNSAFE')

    def test_unsafe_names(self):
        g = self.good()
        names = ['../x', 'project/../x', 'C:/x', 'project/C:/x', '\\x', '/x', 'project/a\\b', 'project/a:b', 'project/CON', 'project/con.txt', 'project/LPT1', 'project/x.', 'project/x ',
                 'project/a//b', 'project/./b', 'project/a<b', 'project/a?b', 'project/a\x01b', 'project/' + 'x' * 240, 'other/file.txt', 'project/dir/']
        for n in names:
            with self.subTest(name=ascii(n)): self.assertNotIn('manifest', self.refused(rezip(g, self.tmp / 'u.zip', add=[(n, b'x')]), 'BACKUP_UNSAFE'), 'refused for its name, before the manifest is read')

    def test_links_encryption_duplicates(self):
        g = self.good()
        def link(zi): zi.external_attr = (stat.S_IFLNK | 0o777) << 16
        self.assertIn('link', self.refused(rezip(g, self.tmp / 'l.zip', add=[('project/sources/link', b'../../x')], info=link), 'BACKUP_UNSAFE'))
        def dos_dir(zi): zi.create_system = 0; zi.external_attr = 0x10
        self.assertIn('folder', self.refused(rezip(g, self.tmp / 'd.zip', add=[('project/sources/folder', b'')], info=dos_dir), 'BACKUP_UNSAFE'))
        msg = self.refused(encrypted(rezip(g, self.tmp / 'e.zip', add=[('project/sources/secret.txt', b'x')]), 'project/sources/secret.txt'), 'BACKUP_UNSAFE'); self.assertIn('encrypted', msg)
        msg = self.refused(rezip(g, self.tmp / 'dup.zip', add=[('project/SANDWICH-PROJECT.JSON', b'{}')]), 'BACKUP_UNSAFE'); self.assertIn('letter case', msg)
        self.assertIn('letter case', self.refused(rezip(g, self.tmp / 'dup2.zip', add=[('project/sources/story/SCENE.md', b'again')]), 'BACKUP_UNSAFE'))

    def test_size_limits(self):
        g = self.good()
        msg = self.refused(rezip(g, self.tmp / 'bomb.zip', add=[('project/sources/zeros.bin', bytes(3 << 20))]), 'BACKUP_TOO_LARGE'); self.assertIn('200 times', msg)
        with mock.patch.object(bk, 'MAX_ENTRIES', 5): self.refused(g, 'BACKUP_TOO_LARGE')
        with mock.patch.object(bk, 'MAX_TOTAL', 1000): self.refused(g, 'BACKUP_TOO_LARGE')
        with mock.patch.object(bk, 'MAX_FILE', 1000): self.refused(g, 'BACKUP_TOO_LARGE')


class Restore(Base):
    def test_collisions_keep_both_and_repeated_import(self):
        src = self.copy('small'); before = state(src); z = bk.make(src, self.tmp / 'b.zip')['backup']; z0 = file_state(z)
        i = bk.inspect(z, self.home); self.assertEqual(i['collisions'], {'folder': 'Small comic', 'folder_exists': False, 'suggested_folder': 'Small comic', 'same_project_id_in': ['small']})
        c, msg = self.code(bk.restore, z, self.home); self.assertEqual(c, 'PROJECT_ID_IN_USE'); self.assertIn('"small"', msg)
        c, msg = self.code(bk.restore, z, self.home, folder='small', keep_both=True); self.assertEqual(c, 'DESTINATION_EXISTS'); self.assertIn('small (2)', msg)
        a = bk.restore(z, self.home, keep_both=True); b = bk.restore(z, self.home, keep_both=True)
        self.assertEqual((a['restored_to'], b['restored_to'], a['kept_both']), ('Small comic', 'Small comic (2)', True))
        self.assertEqual(state(src), before, 'the comic with the same id is not touched: never merged'); self.assertSameProject(src, self.home / 'Small comic')
        self.assertEqual(self.code(bk.restore, z, self.home, folder='.hidden')[0], 'FOLDER_NAME_INVALID'); self.assertEqual(self.code(bk.restore, z, self.home, folder='Sandwich backups')[0], 'FOLDER_NAME_INVALID')
        self.assertEqual(self.code(bk.restore, z, self.home, folder='a/b')[0], 'FOLDER_NAME_INVALID'); self.assertEqual(self.code(bk.restore, z, self.tmp / 'nowhere')[0], 'HOME_NOT_FOUND')
        self.assertEqual(file_state(z), z0)
        outside = self.copy('small', self.tmp / ('elsewhere ' + ODD)); o0 = state(outside); h = self.tmp / ('other home ' + UNICODE); h.mkdir()
        r1 = bk.import_folder(outside, h); self.assertEqual((r1['imported'], r1['restored_to']), (True, 'Small comic'))
        self.assertEqual(self.code(bk.import_folder, outside, h)[0], 'DESTINATION_EXISTS')
        r2 = bk.import_folder(outside, h, folder='Second ' + UNICODE, keep_both=True); self.assertEqual(r2['restored_to'], 'Second ' + UNICODE)
        self.assertEqual(state(outside), o0, 'the original is only read: bytes and times are the same')
        self.assertEqual(sorted(x.name for x in h.iterdir()), sorted(['Small comic', 'Second ' + UNICODE]), 'no temporary ZIP or staging folder is left')
        self.assertSameProject(outside, h / ('Second ' + UNICODE))
        o = bk.import_folder(h / 'Small comic', h); self.assertEqual((o['imported'], o['opened']), (False, 'Small comic'))

    def test_interrupted_restore_is_cleaned_by_the_next(self):
        z = FIX_ZIP['small']; z0 = file_state(z)
        code = ('import sys,os;sys.path.insert(0,sys.argv[1]);from sandwich_studio import backup as bk;n=[0];real=bk.copy_entry\n'
                'def stop(*a):\n n[0]+=1\n if n[0]>3: os._exit(9)\n return real(*a)\n'
                'bk.copy_entry=stop;bk.restore(sys.argv[2],sys.argv[3])')
        r = subprocess.run([PY, '-c', code, str(PRODUCT), z, str(self.home)], cwd=str(PRODUCT), capture_output=True, text=True, timeout=120); self.assertEqual(r.returncode, 9, r.stderr)
        left = [x for x in self.home.iterdir()]; self.assertEqual(len(left), 1); self.assertTrue(bk.STAGING.match(left[0].name)); self.assertTrue((left[0] / bk.MARKER).is_file())
        self.assertFalse(bk.is_comic_folder_name(left[0].name))
        foreign = self.home / '.mine.restoring-00112233'; foreign.mkdir(); (foreign / 'keep.txt').write_text('x')  # no marker: not ours
        busy = self.home / '.busy.restoring-44556677'; busy.mkdir(); f = open(busy / bk.MARKER, 'xb'); bk.draft_store._lock(f, bk.draft_store.OFFSET)  # a restore that is running
        try:
            out = bk.restore(z, self.home)
            self.assertEqual(out['stale_staging_removed'], [left[0].name]); self.assertFalse(left[0].exists())
            self.assertTrue((foreign / 'keep.txt').is_file()); self.assertTrue((busy / bk.MARKER).is_file())
        finally: f.close()
        self.assertSameProject(FIX / 'small', self.home / out['restored_to']); self.assertEqual(file_state(z), z0)

    def test_failed_restore_removes_only_its_staging(self):
        z = FIX_ZIP['small']; keep = self.home / '.other.restoring-aabbccdd'; keep.mkdir(); (keep / 'x').write_text('x')
        with mock.patch.object(bk, 'validate', side_effect=bk.BackupError('RESTORE_CHECK_FAILED: test.')): self.assertEqual(self.code(bk.restore, z, self.home)[0], 'RESTORE_CHECK_FAILED')
        self.assertEqual([x.name for x in self.home.iterdir()], [keep.name]); self.assertTrue((keep / 'x').is_file())

    def test_missing_font_or_artwork_refuses_restore(self):
        src = self.copy('small', self.tmp / 'small'); font = json.loads((src / 'sandwich-project.json').read_text(encoding='utf-8'))['lettering']['font']['path']; (src / font).unlink()
        z = bk.make(src, self.tmp / 'nofont.zip')['backup']  # a backup of a damaged project is still made: it is a copy, not a judgement
        c, msg = self.code(bk.restore, z, self.home, folder='x'); self.assertEqual(c, 'RESTORE_CHECK_FAILED'); self.assertIn('STALE_SOURCE: lettering font', msg)
        self.assertEqual(list(self.home.iterdir()), [])
        src = self.decided(self.tmp / 'decided'); art = ws.Workspace(src).current_source('PAGE_001')['path']; (src / art).unlink()
        z = bk.make(src, self.tmp / 'noart.zip')['backup']; c, msg = self.code(bk.restore, z, self.home); self.assertEqual(c, 'RESTORE_CHECK_FAILED'); self.assertIn('artwork', msg)
        self.assertEqual(list(self.home.iterdir()), [])

    def test_altered_selected_copy_refuses_restore(self):
        src = self.decided(self.tmp / 'decided'); p = src / 'selected' / 'PAGE_001.png'; p.write_bytes(p.read_bytes() + b'x')
        z = bk.make(src, self.tmp / 'alt.zip')['backup']; c, msg = self.code(bk.restore, z, self.home); self.assertEqual(c, 'RESTORE_CHECK_FAILED'); self.assertIn('SELECTED', msg)
        self.assertEqual(list(self.home.iterdir()), [])


if __name__ == '__main__':
    unittest.main()
