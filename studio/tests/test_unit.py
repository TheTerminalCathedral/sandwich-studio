"""UNIT TESTS: project configuration, canonical identity, inherited geometry determinism."""
import json, subprocess, tempfile, unittest
from pathlib import Path
from support import PRODUCT, PY, project_copy
import sys
sys.path.insert(0, str(PRODUCT))
from sandwich_lettering import project as P


class ProjectConfig(unittest.TestCase):
    def test_root_is_required(self):
        import os
        old = os.environ.pop(P.ENV, None)
        try:
            with self.assertRaisesRegex(P.ProjectError, 'PROJECT_ROOT_REQUIRED'): P.resolve_root(None)
        finally:
            if old is not None: os.environ[P.ENV] = old

    def test_root_must_contain_project_file(self):
        with tempfile.TemporaryDirectory() as t:
            with self.assertRaisesRegex(P.ProjectError, 'PROJECT_FILE_MISSING'): P.resolve_root(t)

    def test_explicit_root_loads(self):
        with tempfile.TemporaryDirectory() as t:
            root = project_copy(t); proj = P.load(P.resolve_root(str(root)))
            self.assertEqual(proj.project_id, 'DEMO_PROJECT_001'); self.assertTrue(proj.page_dir('PAGE_001').is_dir())
            with self.assertRaisesRegex(P.ProjectError, 'PAGE_NOT_IN_PROJECT'): proj.page_dir('NOPE')

    def test_absolute_and_parent_paths_rejected(self):
        for bad in ('C:/x/font.ttf', '/x/font.ttf', '../font.ttf', 'fonts\\a.ttf'):
            with tempfile.TemporaryDirectory() as t:
                root = project_copy(t); f = root / 'sandwich-project.json'; d = json.loads(f.read_text(encoding='utf-8'))
                d['lettering']['font']['path'] = bad; f.write_text(json.dumps(d), encoding='utf-8')
                with self.assertRaisesRegex(P.ProjectError, 'PROJECT_PATH'): P.load(root)


class EngineDeterminism(unittest.TestCase):
    def test_fit_and_scene_are_deterministic_across_processes(self):
        code = ("import sys,json;sys.path.insert(0,sys.argv[2]);from sandwich_lettering import engine as e;e.load(sys.argv[1],'PAGE_001',1);"
                "s=e.read(e.HERE/'INITIAL_STATE.json');sc=e.xp.scene(s);print(json.dumps([e.digest(s),e.digest(sc['svg']),sc['items'][0]['lines'],sc['hard_findings']]))")
        with tempfile.TemporaryDirectory() as t:
            root = project_copy(t)
            outs = [subprocess.run([PY, '-I', '-c', code, str(root), str(PRODUCT)], capture_output=True, text=True, timeout=180) for _ in range(2)]
            for o in outs: self.assertEqual(o.returncode, 0, o.stderr)
            a, b = (json.loads(o.stdout) for o in outs)
            self.assertEqual(a, b); self.assertEqual(a[3], 0)

    def test_inherited_definitions_present(self):
        for name in ('body_contour.py', 'tail_b3.py', 'fit_worker.py'):
            self.assertTrue((PRODUCT / 'sandwich_lettering/inherited' / name).is_file())


if __name__ == '__main__':
    unittest.main()
