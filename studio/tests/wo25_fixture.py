"""WO25 shared test fixture. SIMULATED HUMAN: every HUMAN decision in this project (appointing the story source, the
SELECTED approvals, the FINAL decision) is made by this test helper calling the product's own writers in-process, as
the existing tests do (test_creator_journey.Final, test_four_findings). No real person and no real Codex takes part;
the agent steps use the real agent command (test_agent_parity.agent) with a simulated Connect Codex. Nothing outside
the product folder and the system temporary folder is used.

API (simple on purpose; other WO25 test files use it too):
    project_with_decisions(name='My Comic') -> Path
        A fresh copy of the built project in its own new temporary folder (`path.parent` belongs to the caller and may
        be deleted). The project: the demo comic (two characters, two pages) with an appointed story source (the Kettle
        Lighthouse example package, proposed and then appointed), saved revisions on both pages (PAGE_001 two, PAGE_002
        one), SELECTED on both pages, FINAL on PAGE_001 only, a newer working draft on PAGE_001 (saved after the decisions), and one PREPARED work order for PAGE_002.
    facts(path) -> dict
        {'project_id', 'story_version', 'pages': {PAGE: {'selected', 'selected_event', 'final', 'final_event'}}},
        read with Approvals.head / final_head only (writes nothing).

The project is built once per test process (lazily, into tempfile.mkdtemp) and removed when the process ends."""
import atexit, shutil, tempfile
from pathlib import Path
from support import PRODUCT
from test_agent_parity import agent
from sandwich_studio import approvals as ap, project_init, story, work_orders, workspace as ws

EXAMPLE = PRODUCT / 'examples' / 'story-handoff-kettle-lighthouse'
_BUILT = None


def _draft(p, page, move=None):
    """A SIMULATED agent step: (optionally) one edit, then a saved preview. Returns the head."""
    h = agent(p, 'lettering.show', page=page)
    if move is not None:
        b = h['balloons'][1]; agent(p, 'lettering.move', page=page, state_hash=h['head']['hash'], revision=h['head']['revision'], balloon=b['id'], x_pt=move[0], y_pt=move[1]); h = agent(p, 'lettering.show', page=page)
    agent(p, 'lettering.save_preview', page=page, state_hash=h['head']['hash'], revision=h['head']['revision']); return h['head']


def _approve(A, page, head):
    v = A.prepare(page, head['hash'], head['revision']); n = A.head(page)
    return A.apply(page, {'version_id': v['version_id'], 'approval_revision': n['revision'], 'approval_base_hash': n['hash'], 'confirmation': ap.APPROVE_PHRASE, 'acknowledge_visual_findings': True, 'shown': True}, 'APPROVE')  # SIMULATED HUMAN


def _build():
    tmp = Path(tempfile.mkdtemp(prefix='wo25 fixture ')); atexit.register(shutil.rmtree, tmp, True)
    root = project_init.demo(tmp / 'Kettle Comic')
    s = story.Store(root); pid = s.propose(EXAMPLE, actor='AGENT')['proposal_id']
    s.confirm(pid, None, True, 'HUMAN_LOCAL_BROWSER_SESSION')  # SIMULATED HUMAN: appoints the story source
    h1 = _draft(root, 'PAGE_001'); h2 = _draft(root, 'PAGE_002')
    A = ap.Approvals(ws.Workspace(root)); _approve(A, 'PAGE_001', h1); _approve(A, 'PAGE_002', h2)
    n, f = A.head('PAGE_001'), A.final_head('PAGE_001')
    A.appoint_final('PAGE_001', {'version_id': n['version_id'], 'approval_event': n['hash'], 'final_revision': f['revision'], 'final_base_hash': f['hash'], 'confirmation': ap.FINAL_PHRASE,
                                 'approver': 'SIMULATED HUMAN', 'layout_reference': '', 'final_qa_reference': ''})  # SIMULATED HUMAN
    _draft(root, 'PAGE_001', move=(10, 10))  # a newer working revision after the decisions: the draft now differs from SELECTED
    work_orders.Orders(ws.Workspace(root)).prepare('PAGE_LETTERING_REVIEW_NOTES', page='PAGE_002', actor='AGENT')
    return root


def built():
    global _BUILT
    if _BUILT is None: _BUILT = _build()
    return _BUILT


def project_with_decisions(name='My Comic'):
    dest = Path(tempfile.mkdtemp(prefix='wo25 project ')) / name
    shutil.copytree(built(), dest, copy_function=shutil.copy2); return dest


def facts(path):
    w = ws.Workspace(path); A = ap.Approvals(w); cur = Path(path) / 'sources' / 'story' / 'CURRENT.json'; pages = {}
    for p in w.page_ids():
        h, f = A.head(p), A.final_head(p); pages[p] = {'selected': h['status'], 'selected_event': h['hash'], 'final': f['status'], 'final_event': f['hash']}
    return {'project_id': w.config['project_id'], 'story_version': ws.read_json(cur)['version_id'] if cur.is_file() else None, 'pages': pages}
