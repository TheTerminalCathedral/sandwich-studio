"""English labels and served pages through real Studio and editor processes; user content in any language is kept byte for
byte (see test_english_gate.py for the file gate)."""
import json, shutil, subprocess, tempfile, unittest
from pathlib import Path
from support import PRODUCT, PY
from test_studio import Studio, Editor
from test_story_projects import cli, art, package_copy, edit_manifest
from test_english_gate import foreign
from sandwich_studio import story as st


class Labels(unittest.TestCase):
    def test_known_inherited_labels_are_english(self):
        web = PRODUCT / 'sandwich_lettering' / 'web'
        self.assertIn('Make compact…', (web / 'compact_ui.js').read_text(encoding='utf-8'))
        m = (web / 'manual_editor.js').read_text(encoding='utf-8')
        for label in ('Position and tail', 'Move tail tip', 'Move tail attachment', 'Automatic tail tip', 'Body size', "' Lock '"): self.assertIn(label, m)

    def test_cli_help_and_doctor_are_english(self):
        outs = [subprocess.run([PY, '-m', 'sandwich_studio', *a, '--help'], cwd=str(PRODUCT), capture_output=True, text=True).stdout
                for a in ([], ['story'], ['character'], ['reference'], ['art'], ['page'], ['work-order'], ['doctor'], ['upgrade'], ['version'], ['project-note'])]
        outs.append(subprocess.run([PY, '-m', 'sandwich_studio', 'doctor'], cwd=str(PRODUCT), capture_output=True, text=True).stdout)
        outs.append(subprocess.run([PY, '-m', 'sandwich_lettering', '--help'], cwd=str(PRODUCT), capture_output=True, text=True).stdout)
        for o in outs: self.assertTrue(o.strip()); self.assertEqual(foreign(o), [], o[:200])


class ServedUiAndUserContent(unittest.TestCase):
    """Through real Studio + editor processes: served UI is English; a user story in another language is imported, shown and lettered
    byte for byte; generated work orders are English."""
    def test_english_ui_and_faithful_user_language(self):
        tmp = Path(tempfile.mkdtemp(prefix='english only ')); proj = tmp / 'p'; cli('init', '--project', proj, '--id', 'EN_TEST', '--name', 'English test')
        d = package_copy(tmp, 'other language'); line = 'Pim! La sir\u00e8ne est cass\u00e9e \u2014 encore? Sm\u00f6r,' + chr(230) + chr(248) + chr(229)
        edit_manifest(d, lambda m: m['scenes'][0]['dialogue'][0].update(text=line))
        cli('story', 'import', '--project', proj, '--package', d)
        s = Studio(proj).start()
        try:
            for path in ('/', '/studio.js', '/studio.css'):
                code, raw = s.http.req('GET', path); self.assertEqual(code, 200); self.assertEqual(foreign(raw.decode('utf-8')), [], path)
            code, info = s.http.get('/api/start'); self.assertEqual(foreign(json.dumps(info, ensure_ascii=False)), [])
            pid = st.Store(proj).proposals()[0]
            self.assertEqual(s.nav('/human/story', {'operation': 'CONFIRM_STORY_PROPOSAL', 'proposal_id': pid, 'base_version': None, 'acknowledge_consequences': True, 'confirmation': st.CONFIRM_PHRASE})[0], 200)  # TEST ACTION
            story_view = s.http.get('/api/story')[1]['versioned']['current']['manifest']
            self.assertEqual(story_view['scenes'][0]['dialogue'][0]['text'], line, 'user content shown unchanged')
        finally: s.kill()
        cli('page', 'add', '--project', proj, '--page', 'PAGE_001', '--title', 'Sir\u00e8ne', '--art', art(tmp / 'a.png'), '--from-plan')
        wo, _ = cli('work-order', 'prepare', '--project', proj, '--operation', 'PAGE_LETTERING_REVIEW_NOTES', '--page', 'PAGE_001')
        md = (proj / 'work-orders' / wo['order']['id'] / 'WORK_ORDER.md').read_text(encoding='utf-8'); self.assertEqual(foreign(md), [], 'generated work order is English')
        s = Studio(proj).start()
        try:
            self.assertEqual(s.nav('/human/open-lettering', {'page': 'PAGE_001'})[0], 200); ed = Editor(s.editor_port)
            self.assertEqual(ed.state()['state']['balloons'][0]['text'], line, 'the line is lettered byte for byte')
            for path in ('/', '/app.js', '/manual_editor.js', '/compact_ui.js'):
                code, raw = ed.http.req('GET', path)
                if code == 200: self.assertEqual(foreign(raw.decode('utf-8')), [], path)
            b = ed.state(); r = ed.command({'operation': 'PREVIEW_COMPACT_BALLOON', 'balloon_id': b['state']['balloons'][1]['id'], 'base_hash': b['head']['hash'], 'revision': b['head']['revision'], 'dialogue_hash': b['state']['balloons'][1]['expressive']['text_sha256']})
            msgs = {k: v for k, v in (r[1] if isinstance(r[1], dict) else {}).items() if k in ('error', 'message', 'status', 'reason')}
            self.assertTrue(msgs, r); self.assertEqual(foreign(json.dumps(msgs, ensure_ascii=False)), [], f'compact preview messages are English: {msgs}')
        finally: s.kill()
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == '__main__': unittest.main()
