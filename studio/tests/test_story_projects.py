"""story handoff packages, proposals, HUMAN-confirmed story versions and new-project authoring.

The HUMAN confirmation is made through the Studio's browser channel; these tests send the same-origin headers a
browser sends (TEST ACTIONS, clearly synthetic). Everything else uses the CLI as an agent (Codex) would."""
import json, os, shutil, subprocess, tempfile, unittest
from pathlib import Path
from support import PRODUCT, PY
from test_studio import Studio, Editor
from sandwich_studio import story as st

EXAMPLE = PRODUCT / 'examples' / 'story-handoff-kettle-lighthouse'


def simulated_connection(args):
    """SIMULATED HUMAN: the commands that change a project get the code that Connect Codex would give for it."""
    a = [str(x) for x in args]
    if a[0] == 'project-note' or (a[0], a[1]) in {('story', 'import'), ('character', 'add'), ('character', 'from-story'), ('reference', 'add'), ('art', 'import'), ('page', 'add'), ('work-order', 'prepare'), ('work-order', 'start'), ('work-order', 'submit'), ('work-order', 'validate')} and '--connection' not in a:
        from sandwich_studio import connection, workspace
        try: a += ['--connection', connection.make(workspace.Workspace(a[a.index('--project') + 1]))]
        except (OSError, ValueError, KeyError): pass
    return a


def cli(*args, ok=True):
    args = simulated_connection(args)
    r = subprocess.run([PY, '-m', 'sandwich_studio', *map(str, args)], cwd=str(PRODUCT), capture_output=True, text=True, timeout=600)
    if ok and r.returncode != 0: raise AssertionError(f'{args}: {r.stderr}')
    if r.returncode != 0: return None, r
    try: return json.loads(r.stdout), r
    except json.JSONDecodeError: return r.stdout, r  # init prints a sentence


def art(path, w=954, h=1476):
    from PIL import Image, ImageDraw
    im = Image.new('RGB', (w, h), (240, 240, 235)); d = ImageDraw.Draw(im)
    if min(w, h) < 200: im.save(path); return path
    d.rectangle([40, 40, w - 40, h // 2 - 20], outline=(30, 30, 30), width=6)
    d.rectangle([40, h // 2 + 20, w - 40, h - 40], outline=(30, 30, 30), width=6); d.ellipse([w // 2 - 60, 200, w // 2 + 60, 320], fill=(220, 190, 160)); im.save(path); return path


def package_copy(tmp, name='pkg'):
    d = Path(tmp) / name; shutil.copytree(EXAMPLE, d); return d


def edit_manifest(d, fn):
    p = d / 'story-handoff.json'; m = json.loads(p.read_text(encoding='utf-8')); fn(m); p.write_text(json.dumps(m, indent=1, ensure_ascii=False), encoding='utf-8')


class HandoffValidation(unittest.TestCase):
    def setUp(self): self.tmp = Path(tempfile.mkdtemp(prefix='story handoff '))
    def tearDown(self): shutil.rmtree(self.tmp, ignore_errors=True)

    def test_example_is_valid_and_missing_fields_are_reported_not_invented(self):
        out, _ = cli('story', 'validate', '--package', EXAMPLE); self.assertTrue(out['valid']); self.assertEqual(out['missing_optional'], ['source_documents'])
        d = package_copy(self.tmp); (d / 'visual-notes.md').unlink()
        edit_manifest(d, lambda m: (m.pop('visual_notes'), m.pop('premise'), m['scenes'][1].pop('content'), (d / 'scenes/SC02.md').unlink()))
        out, _ = cli('story', 'validate', '--package', d)
        self.assertEqual(out['missing_optional'], ['premise', 'visual_notes', 'source_documents', 'scene SC02: content'])

    def test_malformed_and_unsafe_packages_are_rejected(self):
        cases = {
            'HANDOFF_DUPLICATE_OR_INVALID_ID': lambda d: edit_manifest(d, lambda m: m['scenes'][1]['dialogue'].append(dict(m['scenes'][0]['dialogue'][0]))),
            'HANDOFF_SCHEMA_UNSUPPORTED': lambda d: edit_manifest(d, lambda m: m.update(schema='SANDWICH_STORY_HANDOFF/v9')),
            'HANDOFF_UNKNOWN_FIELD': lambda d: edit_manifest(d, lambda m: m.update(run_this='rm -rf /')),
            'HANDOFF_SYNOPSIS_FILE_MISSING': lambda d: edit_manifest(d, lambda m: m.update(synopsis='../../outside.md')),
            'HANDOFF_EXTERNAL_REFERENCE': lambda d: (d / 'scenes/SC01.md').write_text('See ![x](https://example.invalid/a.png)\n', encoding='utf-8'),
            'HANDOFF_DIALOGUE_MALFORMED': lambda d: edit_manifest(d, lambda m: m['scenes'][0]['dialogue'][0].update(text='')),
            'HANDOFF_DIALOGUE_UNKNOWN_SPEAKER': lambda d: edit_manifest(d, lambda m: m['scenes'][0]['dialogue'][0].update(speaker='NOBODY')),
            'HANDOFF_UNEXPECTED_FILE': lambda d: (d / 'run.ps1').write_text('Remove-Item -Recurse C:\\', encoding='utf-8'),
            'HANDOFF_FILE_TOO_LARGE': lambda d: (d / 'scenes/SC01.md').write_bytes(b'a' * (st.MAX_FILE + 1)),
            'HANDOFF_MANIFEST_MALFORMED': lambda d: (d / 'story-handoff.json').write_text('{not json', encoding='utf-8'),
            'HANDOFF_PAGE_PLAN_UNKNOWN_REFERENCE': lambda d: edit_manifest(d, lambda m: m['page_plan'][0]['dialogue'].append('SC09_D01')),
            'HANDOFF_SCENE_CONTENT_CONTROL_CHARACTERS': lambda d: (d / 'scenes/SC01.md').write_text('bell\x07', encoding='utf-8'),
            'HANDOFF_CONFIRMATION_FIELD_INVALID': lambda d: edit_manifest(d, lambda m: m.update(human_confirmation={'status': 'HUMAN_APPROVED_FINAL'})),
        }
        for code, damage in cases.items():
            d = package_copy(self.tmp, 'bad_' + code.lower()); damage(d)
            _, r = cli('story', 'validate', '--package', d, ok=False)
            self.assertNotEqual(r.returncode, 0, code); self.assertIn(code, r.stderr, code)
        d = package_copy(self.tmp, 'linked'); target = self.tmp / 'outside.md'; target.write_text('x', encoding='utf-8')
        try: os.link(target, d / 'scenes' / 'SC03.md')
        except OSError: self.skipTest('hard links unavailable')
        edit_manifest(d, lambda m: m['scenes'].append({'id': 'SC03', 'order': 3, 'title': 'Linked', 'content': 'scenes/SC03.md', 'dialogue': []}))
        _, r = cli('story', 'validate', '--package', d, ok=False); self.assertIn('HANDOFF_HARD_LINK', r.stderr)


class StoryJourney(unittest.TestCase):
    """Gate A-L: empty project, import, Story, characters, page, changed proposal + diff, explicit confirmation,
    preserved versions, another installation's view (same product code, fresh process), currentness, rejections."""
    def interrupted(self, tmp, proj):
        """In a copy: an appointment that could not be recorded is not an earlier appointment, and can be asked for again."""
        import unittest.mock
        from sandwich_studio import workspace as ws
        q = tmp / 'Interrupted'; shutil.copytree(proj, q, ignore=shutil.ignore_patterns('STUDIO_WRITER.lock')); S = st.Store(q); cur = S.current()['version_id']; before = ws.Workspace(q).story_versions(); pid = before['proposals'][0]['proposal_id']; real = st.synced
        d = dict(S.proposal(pid)['files']); m = json.loads(d[st.MANIFEST]); m['draft_id'] = m['draft_id'] + 'X'; d[st.MANIFEST] = json.dumps(m).encode(); new = st.package_id(d); S._propose(m, d, new, 'TEST')
        def held(p, b):
            if Path(p).name == 'CURRENT.json': raise OSError(13, 'held', str(p))
            return real(p, b)
        with unittest.mock.patch.object(st, 'synced', held), self.assertRaises(OSError): S.confirm(new, cur, True, 'HUMAN_LOCAL_BROWSER_SESSION')  # TEST ACTION
        v = ws.Workspace(q).story_versions(); self.assertEqual(v['versions'], before['versions']); self.assertEqual(next(p['state'] for p in v['proposals'] if p['proposal_id'] == new), 'PROPOSED_NOT_APPOINTED')
        vd = next(x for x in (q / 'sources/story/versions').iterdir() if x.name not in {y['version_id'] for y in before['versions']}); cf = vd / 'CONFIRMATION.json'; good = cf.read_bytes(); cf.write_text(json.dumps(dict(json.loads(good), proposal_id=pid)))
        with self.assertRaisesRegex(ValueError, 'STORY_VERSION_CORRUPT'): S.confirm(new, cur, True, 'HUMAN_LOCAL_BROWSER_SESSION')  # TEST ACTION
        shutil.rmtree(vd); shutil.copytree(q / 'sources/story/versions' / cur, vd)  # another story planted under the name
        with self.assertRaisesRegex(ValueError, 'STORY_VERSION_CORRUPT'): S.confirm(new, cur, True, 'HUMAN_LOCAL_BROWSER_SESSION')  # TEST ACTION
        shutil.rmtree(vd)
        with unittest.mock.patch.object(st, 'synced', held), self.assertRaises(OSError): S.confirm(new, cur, True, 'HUMAN_LOCAL_BROWSER_SESSION')  # TEST ACTION
        good = cf.read_bytes(); cf.write_text(json.dumps(dict(json.loads(good), channel='FORGED')))
        with self.assertRaisesRegex(ValueError, 'STORY_VERSION_CORRUPT'): S.confirm(new, cur, True, 'HUMAN_LOCAL_BROWSER_SESSION')  # TEST ACTION
        cf.write_bytes(good)
        if os.name == 'nt':
            far = tmp / 'far version'; os.replace(vd, far); subprocess.run(['cmd', '/c', 'mklink', '/J', str(vd), str(far)], check=True, capture_output=True)
            with self.assertRaisesRegex(ValueError, 'STORY_VERSION_CORRUPT'): S.confirm(new, cur, True, 'HUMAN_LOCAL_BROWSER_SESSION')  # TEST ACTION
            os.rmdir(vd); os.replace(far, vd)
        self.assertEqual(S.current()['version_id'], cur)
        r = S.confirm(new, cur, True, 'HUMAN_LOCAL_BROWSER_SESSION'); v = ws.Workspace(q).story_versions(); self.assertEqual([x['version_id'] for x in v['versions']], [x['version_id'] for x in before['versions']] + [r['version_id']])

    def test_story_lifecycle(self):
        tmp = Path(tempfile.mkdtemp(prefix='story journey ')); proj = tmp / 'My Comic'
        cli('init', '--project', proj, '--id', 'MY_COMIC', '--name', 'My comic')                                    # A
        imp, _ = cli('story', 'import', '--project', proj, '--package', EXAMPLE); self.assertTrue(imp['created'])     # B (a proposal)
        again, _ = cli('story', 'import', '--project', proj, '--package', EXAMPLE); self.assertFalse(again['created'])  # repeated import is idempotent
        status, _ = cli('story', 'status', '--project', proj); self.assertIsNone(status['current']); self.assertEqual(status['proposals'][0]['state'], 'PROPOSED_NOT_APPOINTED')
        _, r = cli('page', 'add', '--project', proj, '--page', 'PAGE_001', '--title', 'x', '--art', art(tmp / 'a.png'), '--from-plan', ok=False)
        self.assertIn('NO_APPOINTED_STORY_SOURCE', r.stderr, 'an import is not an appointment')
        studio = Studio(proj).start()
        try:
            self.assertEqual(studio.http.req('POST', '/human/story', {'operation': 'CONFIRM_STORY_PROPOSAL', 'proposal_id': imp['proposal_id'], 'base_version': None, 'acknowledge_consequences': True, 'confirmation': st.CONFIRM_PHRASE}, {'X-Session': studio.token})[0], 409, 'agent-style request without browser origin is refused')
            s, out = studio.nav('/human/story', {'operation': 'CONFIRM_STORY_PROPOSAL', 'proposal_id': imp['proposal_id'], 'base_version': None, 'acknowledge_consequences': True, 'confirmation': 'yes'})
            self.assertEqual(s, 409); self.assertIn('STORY_CONFIRMATION_PHRASE_REQUIRED', out['error'])
            s, v1 = studio.nav('/human/story', {'operation': 'CONFIRM_STORY_PROPOSAL', 'proposal_id': imp['proposal_id'], 'base_version': None, 'acknowledge_consequences': True, 'confirmation': st.CONFIRM_PHRASE})  # TEST ACTION
            self.assertEqual(s, 200, v1)
            s, again = studio.nav('/human/story', {'operation': 'CONFIRM_STORY_PROPOSAL', 'proposal_id': imp['proposal_id'], 'base_version': None, 'acknowledge_consequences': True, 'confirmation': st.CONFIRM_PHRASE})
            self.assertIn('STALE_STORY_APPOINTMENT_RELOAD', again['error'], 'a retry from a stale page never appoints twice')
            s, story_view = studio.http.get('/api/story'); self.assertEqual(story_view['versioned']['current']['version_id'], v1['version_id'])          # C
            self.assertEqual([c['id'] for c in story_view['versioned']['current']['manifest']['characters']], ['OTTILIE', 'PIM'])                       # D
            s, raw = studio.http.req('GET', f"/api/story/file?source={v1['version_id']}&path=scenes/SC01.md"); self.assertEqual(raw, (EXAMPLE / 'scenes/SC01.md').read_bytes(), 'text preserved byte for byte')
        finally: studio.kill()
        out, _ = cli('character', 'from-story', '--project', proj); self.assertEqual(out['added'], ['OTTILIE', 'PIM'])
        out, _ = cli('reference', 'add', '--project', proj, '--character', 'PIM', '--file', art(tmp / 'pim.png', 400, 400)); self.assertTrue(out['asset']['path'].startswith('assets/masters/'))
        src = art(tmp / 'page1.png'); before = src.read_bytes()
        page, _ = cli('page', 'add', '--project', proj, '--page', 'PAGE_001', '--title', 'Fog at the lantern', '--art', src, '--panels', '40,40,874,676;40,758,874,678', '--from-plan', '--assign', 'SC01_D03=P2')  # E
        self.assertEqual(page['balloons'], 3); self.assertEqual(src.read_bytes(), before, 'the imported original is never modified')
        binding = json.loads((proj / 'pages/PAGE_001/DIALOGUE_BINDING.json').read_text(encoding='utf-8'))
        self.assertEqual([e['text'] for e in binding['entries']], ['Pim! The fog horn is broken again.', 'Squawk? Not my fault this time.', 'Then help me find the spare kettle.'])
        self.assertEqual(binding['story_source']['version_id'], v1['version_id'])
        # F: a changed proposal (one line changed, one scene added)
        d2 = package_copy(tmp, 'v2'); (d2 / 'scenes/SC03.md').write_text('Morning. The fog lifts.\n', encoding='utf-8')
        def change(m):
            m['handoff_version'] = 2; m['scenes'][0]['dialogue'][1]['text'] = 'Squawk? Not my fault. Not this time.'
            m['scenes'].append({'id': 'SC03', 'order': 3, 'title': 'Morning', 'content': 'scenes/SC03.md', 'dialogue': []})
        edit_manifest(d2, change); imp2, _ = cli('story', 'import', '--project', proj, '--package', d2)
        status, _ = cli('story', 'status', '--project', proj); prop = next(p for p in status['proposals'] if p['proposal_id'] == imp2['proposal_id'])
        self.assertEqual(prop['diff']['scenes_added'], ['SC03']); self.assertEqual(list(prop['diff']['dialogue_changed']), ['SC01_D02'])                 # G
        self.assertEqual(prop['consequences'], [{'page': 'PAGE_001', 'currentness_after': 'STORY_SOURCE_CHANGED'}])
        self.assertEqual(status['current']['version_id'], v1['version_id'], 'importing never replaces the appointed source')                         # H
        # conflicting revisions + stale replacement
        d3 = package_copy(tmp, 'v1b'); edit_manifest(d3, lambda m: m.update(project_title='Other title'))
        _, r = cli('story', 'import', '--project', proj, '--package', d3, ok=False); self.assertIn('HANDOFF_VERSION_CONFLICT', r.stderr)
        studio = Studio(proj).start()
        try:
            s, out = studio.nav('/human/story', {'operation': 'CONFIRM_STORY_PROPOSAL', 'proposal_id': imp2['proposal_id'], 'base_version': None, 'acknowledge_consequences': True, 'confirmation': st.CONFIRM_PHRASE})
            self.assertIn('STALE_STORY_APPOINTMENT_RELOAD', out['error'])
            s, out = studio.nav('/human/story', {'operation': 'CONFIRM_STORY_PROPOSAL', 'proposal_id': imp2['proposal_id'], 'base_version': v1['version_id'], 'acknowledge_consequences': False, 'confirmation': st.CONFIRM_PHRASE})
            self.assertIn('STORY_CONSEQUENCES_NOT_ACKNOWLEDGED', out['error'])
            s, v2 = studio.nav('/human/story', {'operation': 'CONFIRM_STORY_PROPOSAL', 'proposal_id': imp2['proposal_id'], 'base_version': v1['version_id'], 'acknowledge_consequences': True, 'confirmation': st.CONFIRM_PHRASE})  # TEST ACTION
            self.assertEqual(s, 200, v2); self.assertEqual(v2['previous_version'], v1['version_id'])
            s, pj = studio.http.get('/api/project'); self.assertEqual(pj['pages'][0]['story_source']['state'], 'STORY_SOURCE_CHANGED')                  # K
            self.assertEqual(studio.nav('/human/open-lettering', {'page': 'PAGE_001'})[0], 200, 'a story change never blocks the page; it is shown')
            ed = Editor(studio.editor_port); self.assertEqual(len(ed.state()['state']['balloons']), 3)
        finally: studio.kill()
        _, r = cli('story', 'import', '--project', proj, '--package', EXAMPLE, ok=False); self.assertIn('HANDOFF_VERSION_OLDER_THAN_APPOINTED', r.stderr)
        self.interrupted(tmp, proj)
        self.assertEqual(len(list((proj / 'sources/story/versions').iterdir())), 2)                                                                    # I
        events = [e['event'] for e in st.Store(proj).events()]; self.assertEqual(events.count('STORY_SOURCE_APPOINTED'), 2)
        self.assertEqual(json.loads((proj / 'pages/PAGE_001/DIALOGUE_BINDING.json').read_text(encoding='utf-8')), binding, 'pages keep their bound dialogue')
        # J: the project folder moved (copied) elsewhere opens with identical sources and currentness (fresh process; see the A/B install runs for a second installation)
        moved = tmp / 'Moved copy of My Comic'; shutil.copytree(proj, moved, ignore=shutil.ignore_patterns('STUDIO_WRITER.lock'))
        s2, _ = cli('story', 'status', '--project', moved); self.assertEqual(s2['current']['version_id'], v2['version_id']); self.assertEqual(s2['versions'], sorted([v1['version_id'], v2['version_id']]))
        # partial writes: an interrupted proposal copy is ignored and removed, never counted
        (proj / 'sources/story/proposals/.incoming-deadbeef0001').mkdir(); (proj / 'sources/story/proposals/.incoming-deadbeef0001/story-handoff.json').write_text('{}', encoding='utf-8')
        other = proj / 'sources/story/proposals/.incoming-mine'; other.mkdir(); (other / 'x').write_bytes(b'x')
        s3, _ = cli('story', 'status', '--project', proj); self.assertEqual(len(s3['proposals']), 2, 'never counted')
        self.assertTrue((proj / 'sources/story/proposals/.incoming-deadbeef0001').exists(), 'readers never delete')
        cli('story', 'import', '--project', proj, '--package', d2); self.assertFalse((proj / 'sources/story/proposals/.incoming-deadbeef0001').exists(), 'the next writer removes it'); self.assertEqual((other / 'x').read_bytes(), b'x', 'a folder the program did not name itself is left alone')
        shutil.rmtree(tmp, ignore_errors=True)


class Authoring(unittest.TestCase):
    def test_artwork_and_page_inputs_are_validated(self):
        tmp = Path(tempfile.mkdtemp(prefix='story authoring ')); proj = tmp / 'p'; cli('init', '--project', proj, '--id', 'P_TEST', '--name', 'P')
        for bad, code in [((tmp / 'x.png').write_bytes(b'not an image') and tmp / 'x.png', 'IMAGE_UNREADABLE'), (art(tmp / 'tiny.png', 50, 50), 'IMAGE_DIMENSIONS_OUT_OF_RANGE')]:
            _, r = cli('art', 'import', '--project', proj, '--file', bad, ok=False); self.assertIn(code, r.stderr)
        from PIL import Image
        Image.new('RGB', (400, 400)).save(tmp / 'x.gif'); _, r = cli('art', 'import', '--project', proj, '--file', tmp / 'x.gif', ok=False); self.assertIn('IMAGE_FORMAT_UNSUPPORTED', r.stderr)
        ok, _ = cli('art', 'import', '--project', proj, '--file', art(tmp / 'ok.png')); self.assertTrue((proj / ok['path']).is_file())
        self.assertIn(ok['sha256'], (proj / 'assets/IMPORTS.jsonl').read_text(encoding='utf-8'))
        _, r = cli('character', 'add', '--project', proj, '--id', 'bad id', '--name', 'x', ok=False); self.assertIn('CHARACTER_ID_INVALID', r.stderr)
        cli('character', 'add', '--project', proj, '--id', 'HERO', '--name', 'Hero')
        _, r = cli('character', 'add', '--project', proj, '--id', 'HERO', '--name', 'Other', ok=False); self.assertIn('CHARACTER_EXISTS', r.stderr)
        studio = Studio(proj).start()
        try:
            _, r = cli('character', 'add', '--project', proj, '--id', 'SIDEKICK', '--name', 'S', ok=False); self.assertIn('SINGLE_WORKSPACE_WRITER_ALREADY_RUNNING', r.stderr, 'authoring never races an open Studio')
        finally: studio.kill()
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == '__main__': unittest.main()
