"""PORTABILITY / INDEPENDENCE TESTS: missing dependencies fail closed; file access stays inside the
product, the project, the Python runtime and the temp directory (positive allow-list, audit hook)."""
import json, os, shutil, subprocess, sys, tempfile, unittest
from pathlib import Path
from support import PRODUCT, PY, project_copy, run_start_failure

AUDIT = r'''
import sys, os, json
allowed = [os.path.normcase(os.path.realpath(p)) for p in json.loads(sys.argv[1])]
opened = set(); spawned = []
def hook(event, args):
    if event == 'open' and isinstance(args[0], (str, bytes, os.PathLike)):
        p = os.fsdecode(args[0])
        if not p.startswith('\\\\.\\') and os.path.isabs(p): opened.add(os.path.normcase(os.path.realpath(p)))
    elif event == 'subprocess.Popen': spawned.append(' '.join(os.fsdecode(a) for a in args[1]) if isinstance(args[1], (list, tuple)) else str(args[1]))
sys.addaudithook(hook)
sys.path.insert(0, sys.argv[3])
from sandwich_lettering import server as s
s.bind(sys.argv[2], 'PAGE_001', 8811)
st = s.state(); h = s.head(); b = st['balloons'][0]
s.command({'operation': 'MOVE', 'balloon_id': b['id'], 'origin_micropt': [b['origin_micropt'][0] + 1000000, b['origin_micropt'][1]], 'base_hash': h['hash'], 'revision': h['revision']})
h = s.head(); s.command({'operation': 'RESIZE', 'balloon_id': b['id'], 'width_micropt': 160000000, 'base_hash': h['hash'], 'revision': h['revision']})
ex = s.command({'operation': 'EXPORT'})
raster = json.load(open(os.path.join(s.H, 'exports', ex['state_hash'], 'raster-input.json'), encoding='utf-8'))
outside = sorted(p for p in opened if not any(p == a or p.startswith(a + os.sep) for a in allowed))
print(json.dumps({'outside': outside, 'opened': len(opened), 'spawned': spawned, 'raster_source': raster['source']}))
'''


class Independence(unittest.TestCase):
    def test_file_access_allow_list(self):
        import tempfile as tf
        with tempfile.TemporaryDirectory() as t:
            root = project_copy(t)
            allowed = [str(PRODUCT), str(root), sys.prefix, sys.base_prefix, tf.gettempdir()]
            done = subprocess.run([PY, '-I', '-c', AUDIT, json.dumps(allowed), str(root), str(PRODUCT)], capture_output=True, text=True, timeout=300)
            self.assertEqual(done.returncode, 0, done.stderr)
            r = json.loads(done.stdout.strip().splitlines()[-1])
            self.assertEqual(r['outside'], [], r['outside'])
            self.assertGreater(r['opened'], 10)
            self.assertFalse(Path(r['raster_source']).is_absolute())
            self.assertTrue((root / r['raster_source']).resolve().is_relative_to(root.resolve()))
            raster_calls = [c for c in r['spawned'] if 'raster.cjs' in c]
            self.assertEqual(len(raster_calls), 1, r['spawned'])
            self.assertIn(str(PRODUCT / 'sandwich_lettering' / 'raster.cjs'), raster_calls[0])
            self.assertEqual(len(r['spawned']), 4, r['spawned'])  # sharp load + sharp location + canvas location checks + one raster call
            self.assertTrue(any("@napi-rs/canvas" in c for c in r['spawned']))

    def test_port_in_use_fails_closed(self):
        import socket
        with tempfile.TemporaryDirectory() as t, socket.socket() as other:
            other.bind(('127.0.0.1', 0)); other.listen(1); port = other.getsockname()[1]
            code, err = run_start_failure(project_copy(t), args=['--port', str(port)])
            self.assertEqual(code, 2); self.assertIn('PORT_IN_USE', err)

    def test_paths_cannot_escape_project_root(self):
        import json as j
        outside = Path(tempfile.gettempdir()).resolve()
        cases = [('pages/PAGE_001/INITIAL_STATE.json', lambda d: d['registration']['source'].__setitem__('path', str(outside / 'x.png')), 'PROJECT_PATH'),
                 ('pages/PAGE_001/INITIAL_STATE.json', lambda d: d['registration']['source'].__setitem__('path', '../x.png'), 'PROJECT_PATH'),
                 ('pages/PAGE_001/FONT_SOURCE_BINDING.json', lambda d: d['manifests'][0].__setitem__('path', '../../fonts/PROVENANCE.json'), 'PROJECT_PATH'),
                 ('fonts/comic-neue/PROVENANCE.json', lambda d: d['fonts'][0].__setitem__('filename', '../../../x.ttf'), 'PROJECT_PATH')]
        for rel, mutate, code in cases:
            with tempfile.TemporaryDirectory() as t:
                root = project_copy(t); f = root / rel; d = j.loads(f.read_text(encoding='utf-8')); mutate(d); f.write_text(j.dumps(d), encoding='utf-8')
                if rel.endswith('PROVENANCE.json'):  # keep the manifest hash binding consistent so only the path check can fail
                    b = root / 'pages/PAGE_001/FONT_SOURCE_BINDING.json'; bd = j.loads(b.read_text(encoding='utf-8'))
                    import hashlib; bd['manifests'][0]['sha256'] = hashlib.sha256(f.read_bytes()).hexdigest().upper(); b.write_text(j.dumps(bd), encoding='utf-8')
                rc, err = run_start_failure(root); self.assertEqual(rc, 2, err); self.assertIn(code, err, (rel, err))

    def test_missing_project_root(self):
        code, err = run_start_failure(None); self.assertEqual(code, 2); self.assertIn('PROJECT_ROOT_REQUIRED', err)

    def test_missing_font(self):
        with tempfile.TemporaryDirectory() as t:
            root = project_copy(t); (root / 'fonts/comic-neue/ComicNeue-Regular.ttf').unlink()
            code, err = run_start_failure(root); self.assertEqual(code, 2); self.assertIn('PROJECT_FONT_MISSING', err)

    def test_tampered_art_fails_closed(self):
        with tempfile.TemporaryDirectory() as t:
            root = project_copy(t); art = root / 'art/PAGE_001_ART.png'; art.write_bytes(art.read_bytes() + b'x')
            code, err = run_start_failure(root); self.assertEqual(code, 2); self.assertIn('STALE_ART_BINDING', err)

    def test_missing_node(self):
        with tempfile.TemporaryDirectory() as t:
            root = project_copy(t)
            code, err = run_start_failure(root, args=['--node', str(Path(t) / 'no-node.exe')])
            self.assertEqual(code, 2); self.assertIn('NODE_REQUIRED', err)

    def test_missing_sharp(self):
        with tempfile.TemporaryDirectory() as t:
            product = Path(t) / 'product without node modules'
            shutil.copytree(PRODUCT, product, ignore=shutil.ignore_patterns('node_modules', '.venv', '__pycache__'))
            code, err = run_start_failure(project_copy(t), product=product)
            self.assertEqual(code, 2); self.assertIn('SHARP_REQUIRED', err)


if __name__ == '__main__':
    unittest.main()
