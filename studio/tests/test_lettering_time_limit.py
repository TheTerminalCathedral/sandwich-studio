"""UNIT TESTS (issue #9), synthetic demo project only: the time limit of an editor edit covers the edit, not checking
the same font files again for every line the wrap search tries. Each scenario runs the lettering editor's own command
in a fresh process, with a virtual clock that moves only when a file is checked, so the result does not depend on how
fast or how busy the machine is."""
import json, shutil, subprocess, tempfile, unittest
from pathlib import Path
from support import PRODUCT, PY
from test_story_projects import cli

DRIVER = r'''
import json, sys, threading
sys.path.insert(0, sys.argv[2])
from sandwich_lettering import server as s, engine as e, wrap_search as w, expressive as xp
s.bind(sys.argv[1], 'PAGE_001', 8896)
task = json.loads(sys.argv[3]); CLOCK = [0.0]; CHECKS = [0]; FILES = {}; IN_EDIT = [False]; real_sha = e.sha
FACE_FILES = {str(e.P(r[k])) for f in xp.CATALOG.values() for r in f['faces'].values() for k in ('path', 'license_path', 'provenance_path', 'qualification_receipt') if r.get(k)}
def sha(p):  # every file check costs task['cost'] seconds of the virtual clock: a slow or busy disk, made exact
    CHECKS[0] += 1; CLOCK[0] += task['cost']; FILES[str(p)] = FILES.get(str(p), 0) + 1; return real_sha(p)
e.sha = sha; w.time = type('VirtualTime', (), {'perf_counter': staticmethod(lambda: CLOCK[0])})()
b0 = s.state()['balloons'][0]; bid = b0['id']; x, y = b0['origin_micropt']; width = b0['width_micropt']
EDITS = {'MOVE': {'origin_micropt': [x + 3000000, y + 2000000]}, 'RESIZE': {'width_micropt': width + 6000000}}
def edit(op, origin, base=None):
    h = base or s.head(); q = {'operation': op, 'balloon_id': bid, 'base_hash': h['hash'], 'revision': h['revision'], **EDITS[op]}
    try:
        if origin == 'HUMAN_UI': s.command({'operation': 'GET_STATE'}, 'HUMAN_UI'); q['dialogue_hash'] = b0['expressive']['text_sha256']  # what the open editor shows first
        else: CHECKS[0] = 0; q = s.agent_request(dict(q, instruction='SYNTHETIC TEST INSTRUCTION'))
        asked = CHECKS[0]; CHECKS[0] = 0; FILES.clear(); start = CLOCK[0]
        IN_EDIT[0] = True; s.command(q, origin); error = None
    except Exception as ex: error = str(ex); asked = locals().get('asked')
    finally: IN_EDIT[0] = False
    face = [n for f, n in FILES.items() if f in FACE_FILES]
    return {'op': op, 'error': error, 'checks': CHECKS[0], 'request_checks': asked if origin != 'HUMAN_UI' else None, 'face_files': len(face), 'revision': s.head()['revision']}
out = {}
if task['do'] == 'edits':
    out['edits'] = [edit(op, task['origin']) for op in ('MOVE', 'RESIZE')]
elif task['do'] == 'stale_licence':
    out['edits'] = [edit('MOVE', 'HUMAN_UI')]
    r = xp.face(xp.default_family(), 'REGULAR'); f = e.P(r['license_path']); f.write_bytes(f.read_bytes() + b' ')  # the face's licence changes on disk
    out['edits'].append(edit('RESIZE', 'HUMAN_UI'))
elif task['do'] == 'changed_during_edit':
    r = xp.face(xp.default_family(), 'REGULAR'); f = e.P(r['license_path']); calls = [0]; real_check = w.check_budget
    def check_budget(partition=False):  # the licence changes while the wrap search of the edit is running
        calls[0] += IN_EDIT[0]  # only inside the edit itself
        if IN_EDIT[0] and calls[0] == task['at']: f.write_bytes(f.read_bytes() + b' ')
        return real_check(partition)
    w.check_budget = check_budget; out['edits'] = [edit('RESIZE', 'HUMAN_UI')]; out['calls'] = calls[0]
elif task['do'] == 'concurrent':
    base = s.head(); results = []; go = threading.Barrier(2)
    def one(op): go.wait(); results.append(edit(op, 'HUMAN_UI', base))
    t = [threading.Thread(target=one, args=(op,)) for op in ('MOVE', 'RESIZE')]; [a.start() for a in t]; [a.join() for a in t]
    out['edits'] = sorted(results, key=lambda r: r['error'] or '')
elif task['do'] == 'scope':
    fam = xp.default_family(); CHECKS[0] = 0; xp.face(fam, 'REGULAR'); xp.face(fam, 'REGULAR'); out['outside'] = CHECKS[0]
    seen = []; token = s.FACES_CHECKED.set({})  # as command() does
    CHECKS[0] = 0; xp.face(fam, 'REGULAR'); xp.face(fam, 'REGULAR'); out['inside'] = CHECKS[0]
    th = threading.Thread(target=lambda: seen.append(s.FACES_CHECKED.get())); th.start(); th.join()
    s.FACES_CHECKED.reset(token); out['other_thread'] = seen[0]; out['after'] = s.FACES_CHECKED.get()
st = s.state(); [b.pop('protected_properties', None) for b in st['balloons']]
out['state'] = st; out['revision'] = s.head()['revision']
print(json.dumps(out))
'''


class TimeLimit(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix='time limit ')); cls.demo = cls.tmp / 'demo'; cli('init', '--demo', '--project', cls.demo)
    @classmethod
    def tearDownClass(cls): shutil.rmtree(cls.tmp, ignore_errors=True)

    def run_task(self, name, **task):
        p = self.tmp / name; shutil.copytree(task.get('source') or self.demo, p)
        r = subprocess.run([PY, '-c', DRIVER, str(p), str(PRODUCT), json.dumps(task)], capture_output=True, text=True, encoding='utf-8', timeout=600, cwd=str(PRODUCT))
        self.assertEqual(r.returncode, 0, r.stderr[-3000:]); return json.loads(r.stdout)

    def test_a_ui_resize_does_not_check_files_again_for_every_line_and_stays_inside_the_limit_on_a_slow_disk(self):
        out = self.run_task('slow ui', do='edits', origin='HUMAN_UI', cost=0.01)
        move, resize = out['edits']
        for e in (move, resize): self.assertIsNone(e['error'], e); self.assertGreater(e['face_files'], 0, 'the font files are still checked in every edit')
        self.assertLessEqual(resize['checks'], 2 * move['checks'], f"the lines a RESIZE tries add no file checks ({move['checks']} for MOVE, {resize['checks']} for RESIZE)")
        self.assertLess(resize['checks'], 100, 'far inside 3 seconds at 10 ms per file check'); self.assertEqual(out['revision'], 2)

    def test_the_same_edits_through_the_agent_give_the_same_state(self):
        ui, ag = self.run_task('ui', do='edits', origin='HUMAN_UI', cost=0.01), self.run_task('agent', do='edits', origin='AGENT_INSTRUCTED', cost=0.01)
        self.assertEqual([e['error'] for e in ui['edits'] + ag['edits']], [None] * 4); self.assertEqual((ui['revision'], ag['revision']), (2, 2))
        self.assertEqual(ui['state'], ag['state'], 'the HUMAN and the agent get the same lettering for the same edits')
        self.assertEqual([e['face_files'] for e in ui['edits']], [e['face_files'] for e in ag['edits']], 'both ways check the same face files')

    def test_66_an_agent_edit_lays_out_the_present_page_without_checking_the_fonts_for_every_line(self):
        from test_agent_parity import agent  # a page after a short sequence of agent edits, with bold and regular text, as in the report
        p = self.tmp / 'styled'; shutil.copytree(self.demo, p); r = agent(p, 'lettering.show', page='PAGE_001'); ids = [b['id'] for b in r['balloons']]
        for k in range(8):
            h = r['head']; op, extra = [('lettering.resize', {'width_pt': 110 + 3 * k}), ('lettering.move', {'x_pt': 60 + k, 'y_pt': 60 + k}), ('lettering.tail_tip', {'x_pt': 120 + k, 'y_pt': 200}), ('lettering.text_style', {'style': 'BOLD' if k < 4 else 'REGULAR'})][k % 4]
            r = agent(p, op, page='PAGE_001', balloon=ids[k % len(ids)], state_hash=h['hash'], revision=h['revision'], **extra)
        out = self.run_task('agent request', do='edits', origin='AGENT_INSTRUCTED', cost=0.01, source=str(p))
        for e in out['edits']:
            self.assertIsNone(e['error'], e); self.assertLess(e['request_checks'], 100, f"the layout before an agent edit checks each face once (issue #66): {e['request_checks']} file checks")
            self.assertGreater(e['face_files'], 0, 'the edit itself still checks the font files before it writes')

    def test_a_real_time_limit_still_refuses_and_saves_nothing(self):
        out = self.run_task('very slow', do='edits', origin='HUMAN_UI', cost=1.0)  # one second per file check: far over 3 seconds
        move, resize = out['edits']
        for e in (move, resize): self.assertIn('REFLOW_TIME_LIMIT', e['error'] or '', e)
        self.assertEqual((move['revision'], resize['revision'], out['revision']), (0, 0, 0), 'nothing was saved')

    def test_a_changed_face_licence_is_found_in_the_next_edit(self):
        move, resize = self.run_task('stale licence', do='stale_licence', cost=0.0)['edits']
        self.assertIsNone(move['error']); self.assertIn('STALE_FONT_PROVENANCE', resize['error'] or '', resize); self.assertEqual(resize['revision'], 1, 'the refused edit saved nothing')

    def test_a_face_file_changed_during_the_edit_is_found_before_the_write(self):
        for at in (5, 150):  # early in the wrap search, and late in it (the layout of a RESIZE makes about 190 calls)
            out = self.run_task(f'changed during edit {at}', do='changed_during_edit', cost=0.0, at=at); resize, = out['edits']
            self.assertGreaterEqual(out['calls'], at, 'the licence changed inside the edit, before the write')
            self.assertIn('STALE_FONT_PROVENANCE', resize['error'] or '', (at, resize)); self.assertEqual(resize['revision'], 0, 'nothing was saved')

    def test_two_edits_from_the_same_state_at_once_one_wins_and_the_other_is_a_conflict(self):
        out = self.run_task('concurrent', do='concurrent', cost=0.01); a, b = out['edits']
        self.assertIsNone(a['error'], a); self.assertIn('STATE_CONFLICT_STALE_WRITE', b['error'] or '', b); self.assertEqual(out['revision'], 1)

    def test_the_once_per_command_check_stays_in_its_command(self):
        out = self.run_task('scope', do='scope', cost=0.0)
        self.assertEqual(out['outside'], 2 * out['inside'], 'outside a command every call checks the files, as before')
        self.assertGreater(out['inside'], 0); self.assertIsNone(out['other_thread'], 'another request thread checks for itself'); self.assertIsNone(out['after'])


if __name__ == '__main__': unittest.main()
