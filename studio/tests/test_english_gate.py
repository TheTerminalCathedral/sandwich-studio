"""English-only public product (permanent requirement). Every product-owned text - Studio UI, lettering editor, dialogs,
CLI help and diagnostics, agent catalog, generated files, documentation, comments and synthetic examples - is English.
User-authored content in any language is shown unchanged. The words that must not appear are kept as fingerprints
(word_fingerprints.json), so this test brings none of them into the product. Verbatim licence texts (LICENSES/,
third_party/) are exempt: they are reproduced as their owners wrote them."""
import hashlib, html, json, os, re, shutil, subprocess, sys, tempfile, unicodedata, unittest, urllib.parse
from pathlib import Path
from support import PRODUCT, PY
from sandwich_lettering import english, native
from sandwich_studio import actions, decisions, upgrade, work_orders

LETTERS = re.compile('[' + ''.join(map(chr, (0xe6, 0xf8, 0xe5, 0xc6, 0xd8, 0xc5))) + ']')
PRINTS = set(json.loads((PRODUCT / 'tests/word_fingerprints.json').read_text(encoding='utf-8'))['fingerprints'])
BINARY = {'.png', '.ttf'}
VERBATIM = ('LICENSES/', 'third_party/')


def known(word): return hashlib.sha256(('word:' + word).encode()).hexdigest()[:12] in PRINTS


def readings(text):
    """The text as written and as a reader would see it: escapes, entities and percent codes resolved, letters composed."""
    u = re.sub(r'\\u([0-9a-fA-F]{4})', lambda m: chr(int(m.group(1), 16)), text)
    v = re.sub(r'\\x([0-9a-fA-F]{2})|\\u\{([0-9a-fA-F]{1,6})\}|\\U([0-9a-fA-F]{8})|%u([0-9a-fA-F]{4})', lambda m: chr(int(next(g for g in m.groups() if g), 16) % 0x110000), text)
    return {unicodedata.normalize('NFKC', x).replace(chr(0xad), '') for x in (text, u, v, html.unescape(html.unescape(text)), urllib.parse.unquote(text), urllib.parse.unquote(text, 'latin-1'))}


def foreign(text):
    """Letters and words of the other language, also inside identifiers (snake_case, camelCase) and file names."""
    out = []
    for t in readings(text):
        out += LETTERS.findall(t)
        for tok in set(re.findall(r'[^\W\d_]+', t)):
            out += [w for w in {tok.lower(), *(x.lower() for x in re.findall('[A-Z]?[a-z\\u00df-\\u00ff]+|[A-Z]+(?![a-z])', tok))} if known(w)]
    return out


class ProductFiles(unittest.TestCase):
    def test_the_detector_works(self):
        self.assertGreater(len(PRINTS), 450)
        for w in (''.join(map(chr, x)) for x in ((105, 107, 107, 101), (118, 230, 108, 103), (102, 101, 106, 108, 101, 110))): self.assertTrue(foreign(w)); self.assertTrue(foreign('x_' + w.upper() + '_y')); self.assertTrue(foreign('get' + w.capitalize()))
        ae = chr(230)
        for w in ('v' + ae + 'lg', 'v' + chr(92) + 'u00e6lg', 'v&ae' + 'lig;lg', 'v%C3' + '%A6lg', 'a' + chr(0x30a), 'v' + 'aelg', 'hen' + 'tSide', 'hen' + 't_side', 'v' + chr(92) + 'xe6lg', 'v%' + 'E6lg', 'v&amp;ae' + 'lig;lg', 'ik' + chr(0xad) + 'ke'): self.assertTrue(foreign(w), ascii(w))
        self.assertEqual(foreign('Save checkpoint + preview. Undo, redo, side by side; give it a name and store it.'), [])

    def test_every_distributed_file_is_english(self):
        bad, seen = [], 0
        for p in sorted(PRODUCT.rglob('*')):
            rel = p.relative_to(PRODUCT).as_posix()
            if not p.is_file() or {'node_modules', '.venv', '__pycache__'} & set(p.relative_to(PRODUCT).parts): continue
            if foreign(rel): bad.append('file name: ' + rel)
            if p.suffix.lower() in BINARY or rel.startswith(VERBATIM): continue
            seen += 1
            for n, line in enumerate(p.read_text(encoding='utf-8').splitlines(), 1):
                hit = foreign(line)
                if hit: bad.append(f'{rel}:{n}: {sorted(set(hit))}')
        self.assertGreater(seen, 100); self.assertEqual(bad, [], '\n'.join(bad[:30]))


class SystemTexts(unittest.TestCase):
    """Windows and the browser speak the language of the computer; the product does not pass that on."""
    def test_system_errors_are_english_whatever_windows_says(self):
        bs = chr(92); self.assertEqual(english.english("[WinError 5] SYSTEM TEXT IN ANOTHER LANGUAGE: 'C:" + bs + "x'"), "access was denied (Windows error 5): 'C:" + bs + "x'"); self.assertIn('Windows error 9999', english.english('[WinError 9999] SYSTEM TEXT'))
        ex = OSError(13, 'SYSTEM TEXT', 'C:' + bs + 'a folder' + bs + 'page.png', 32); self.assertEqual(english.said(ex), 'another program is using the file (Windows error 32): page.png'); self.assertEqual(english.said(ValueError('CODE: words')), 'CODE: words')
        for f in sorted((PRODUCT / 'sandwich_studio').glob('*.py')) + [PRODUCT / 'sandwich_lettering' / n for n in ('server.py', 'agent_ops.py', 'replace_art.py')]:
            for n, l in enumerate(f.read_text(encoding='utf-8').splitlines(), 1):
                self.assertFalse('str(ex)' in l and 'not in str(ex): raise' not in l and f.name != 'codex_task.py', f'{f.name}:{n} would show a system error in the language of the computer'); self.assertNotIn('{ex}', l, f.name)

    def test_no_command_or_server_shows_a_raw_traceback_or_a_shell_prompt(self):
        for f in ('sandwich_studio/server.py', 'sandwich_lettering/server.py'): self.assertIn('def handle_error(self', (PRODUCT / f).read_text(encoding='utf-8'))
        for a in (['--project', 'no-such-folder', '--page', 'PAGE_001'], ['--project', 'no-such-folder', '--page', 'PAGE_001', '--replace']): r = subprocess.run([PY, '-m', 'sandwich_lettering.qualify_faces', *a], cwd=str(PRODUCT), capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=120); self.assertNotEqual(r.returncode, 0); self.assertNotIn('Traceback', r.stderr); self.assertIn('sandwich-lettering: ', r.stderr)
        for p in sorted((PRODUCT / 'scripts').glob('*.ps1')): t = p.read_text(encoding='utf-8'); self.assertNotIn('Mandatory', t, p.name); self.assertNotIn('param(', t, p.name); self.assertNotIn('Read-Host', t)
        self.assertNotIn('alert(', (PRODUCT / 'sandwich_studio/web/studio.js').read_text(encoding='utf-8'))

    def test_the_start_script_answers_every_wrong_call_itself(self):
        if os.name != 'nt': self.skipTest('PowerShell script')
        with tempfile.TemporaryDirectory(prefix='start script ') as d:
            for a, code in ((), 'PROJECT_REQUIRED'), (('-Project',), 'USAGE'), (('-P', 'x'), 'USAGE'), (('-Project', 'x', '-Port', 'abc'), 'PORT_INVALID'), (('-Project', 'x', '-Port', '99999'), 'PORT_INVALID'), (('-Project', 'x', '-StudioHome', 'Q:' + chr(92) + 'nope'), 'NO_ACTIVE_VERSION'), (('-Project', 'x', '-StudioHome', 'a|b<'), ''), (('extra',), 'USAGE'):
                r = subprocess.run(['powershell', '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', str(PRODUCT / 'scripts/start-studio.ps1'), *a], cwd=d, capture_output=True, text=True, errors='replace', timeout=60); self.assertEqual((r.returncode, r.stderr), (2, ''), a); self.assertIn(code, r.stdout, a)

    def test_window_buttons_and_file_picker_are_named_by_the_product(self):
        js = (PRODUCT / 'sandwich_studio/web/studio.js').read_text(encoding='utf-8'); self.assertEqual([b for _, b in native.BUTTONS], ['OK', 'Cancel']); self.assertIn('SetDlgItemTextW', (PRODUCT / 'sandwich_lettering/native.py').read_text(encoding='utf-8')); self.assertIn('Choose a file', js); self.assertIn("type: 'file', id: 'replace-file', hidden: ''", js)
        for p in [*(PRODUCT / 'sandwich_studio/web').glob('*.html'), *(PRODUCT / 'sandwich_lettering/web').glob('*.html')]: t = p.read_text(encoding='utf-8'); self.assertIn('lang="en"', t); self.assertNotIn('type="file"', t)
        for s in ('toLocale', 'Intl.', 'confirm(', 'prompt('): self.assertNotIn(' ' + s, js)

    def test_agent_catalog_decisions_notes_and_verify_texts_are_english(self):
        for t in (json.dumps(actions.catalog()), json.dumps(decisions.KINDS), upgrade.note_text('X'), json.dumps([upgrade.MEANING, upgrade.NEXT, upgrade.CHECKED, upgrade.SAFE, upgrade.RECOVERY]), json.dumps(work_orders.OPERATIONS, default=str)): self.assertEqual(foreign(t), [])

    def test_error_paths_are_english(self):
        tmp = Path(tempfile.mkdtemp(prefix='english errors '))
        for a in (['init', '--project', tmp / 'p', '--id', 'x', '--name', 'n'], ['story', 'validate', '--package', tmp], ['art', 'import', '--project', tmp, '--file', tmp / 'x.png'], ['upgrade', 'verify', '--project', tmp, '--snapshot', tmp], ['work-order', 'list', '--project', tmp], ['serve', '--project', tmp],
                  ['doctor', '--project', tmp], ['agent', '--started-in', tmp, 'status'], ['agent', '--started-in', tmp, 'bogus'], ['upgrade', 'status', '--home', tmp], ['agent', '--help']):
            r = subprocess.run([PY, '-m', 'sandwich_studio', *map(str, a)], cwd=str(PRODUCT), capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=120); self.assertTrue(r.stdout + r.stderr); self.assertEqual(foreign((r.stdout + r.stderr).replace(str(tmp), '')), [], a)
        shutil.rmtree(tmp)


if __name__ == '__main__': unittest.main()
