"""Exact-version HUMAN page review approval, projected to SELECTED; FINAL is a separate HUMAN decision (see below).

Generic extraction of the original Studio's page-approval guarantees:
- PREPARE: an immutable review VERSION is created from a saved lettering revision that is the page's CURRENT draft
  head. Its id is the digest of its identity (project, page, state hash, editor revision, artwork hash, composite and
  SVG hashes, engine identity, checks digest). Files are copied once into the project; nothing later edits them.
- APPROVE (HUMAN browser channel only): the version must still be the current draft head, the artwork must still
  match its binding, there must be no blockers, the exact confirmation phrase is required, and visual findings must be
  acknowledged. The approval head is guarded by optimistic concurrency (revision + hash), so a stale or repeated
  request is refused instead of creating a second decision.
- WITHDRAW (HUMAN only): only the currently approved version; the selected image stays and its record says the
  approval is withdrawn (as in the original); all previous projection bytes are archived.
- Every decision is an immutable, content-addressed event chained to the previous one; CURRENT.json commits it.
  A pending-projection journal recovers interrupted writes (roll forward if CURRENT moved, roll back otherwise).
- A newer working draft never changes an approval: the approval stays bound to its version and the status reports
  `newer_working_version`.
Single writer: the Studio's LOCK. The local HUMAN channel is not cryptographic identity."""
import hashlib, json, os, re, time
from pathlib import Path
from sandwich_lettering.english import said
from sandwich_lettering import export_store, safe_files
from . import problems
from . import review
from .workspace import WorkspaceError, canonical, digest, sha, read_json, need, is_hash

VERSION_FILES = ('REVIEW.png', 'COMPOSITE_400DPI.png', 'LETTERING_400DPI.png', 'lettering.svg', 'scene.json', 'state.json', 'report.json')
EXPORT_FILES = ('REVIEW.png', 'COMPOSITE_400DPI.png', 'LETTERING_400DPI.png', 'lettering.svg', 'scene.json')
REVIEW_POLICY = 'SCENE_FINDINGS/v1'
APPROVE_PHRASE = 'APPROVE_EXACT_PAGE_REVIEW_VERSION'
WITHDRAW_PHRASE = 'WITHDRAW_EXACT_PAGE_APPROVAL_KEEP_ALL_WORK'
FINAL_PHRASE = 'APPOINT_FINAL_FOR_EXACT_SELECTED_PAGE'
FINAL_PHRASES = (FINAL_PHRASE, 'APPOINT_GATE_E_FINAL_FOR_EXACT_SELECTED_PAGE')  # the second: the phrase of 0.6.0-beta.1 and earlier, still accepted


class Refused(WorkspaceError):
    """A pending step that gains no authority."""


class Waiting(WorkspaceError):
    """A pending step cannot be settled now, because a file is in use. The recorded decision is what CURRENT.json says."""


class NotRecorded(WorkspaceError):
    """The decision was not recorded."""
    decision_state = 'NOT_RECORDED'


class Recorded(WorkspaceError):
    """This very decision is already recorded."""
    decision_state = 'RECORDED'


class Unknown(WorkspaceError):
    """Whether the decision was recorded cannot be read at this moment."""
    decision_state = 'UNKNOWN'


# A HUMAN decision and the files made from it are two things:
#   decision_state  NOT_RECORDED, RECORDED (CURRENT.json names it), UNKNOWN (CURRENT.json cannot be read now)
#   output_state    COMPLETE (the copy and its record are there and right), FAILED (missing or different),
#                   RECOVERY_REQUIRED (an interrupted step waits for a file that is in use), NOT_CHECKED (a file is in use), NONE
def atomic(p, data): safe_files.put(p, data)


def classify(scene, policy=REVIEW_POLICY, earlier=False):
    """Page-review classification. The product core has no separate validator report, so only the scene findings
    branch of the original applies. The HUMAN has the final creative authority: only a technical finding (the page cannot
    be drawn as saved) is a blocker; every other finding, HARD_INVALID ones included, needs the HUMAN's acknowledgment
    and never prevents an explicit approval (review.advisory)."""
    need(policy == REVIEW_POLICY, 'UNKNOWN_PAGE_REVIEW_POLICY')
    hard, warnings = [], []
    for f in scene.get('findings', []): (hard if f.get('level') == 'HARD_INVALID' and (earlier or f.get('code') in review.TECHNICAL) else warnings).append(f)  # earlier: how versions were classified before (still valid records)
    return {'blockers': hard, 'warnings': warnings, 'print_ready': False, 'scope': 'HUMAN_PAGE_REVIEW_NOT_PRINT_RELEASE', 'review_policy': policy}


NOT_GIVEN = '(not given)'


def final_references(request):
    """The three optional references of a FINAL decision. What the HUMAN left out is recorded as not given: nothing is filled in."""
    out, given = {}, []
    for k in ('approver', 'layout_reference', 'final_qa_reference'):
        x = request.get(k); x = NOT_GIVEN if x is None or x == '' else x
        need(isinstance(x, str) and len(x) <= 200 and not any(ord(c) < 32 or ord(c) == 127 for c in x) and x.strip() != '', 'FINAL_REFERENCE_INVALID: ' + k + ' (one line, up to 200 characters, or leave it empty)')
        out[k] = x.strip()
        if out[k] != NOT_GIVEN: given.append(k)
    return out, given


class Approvals:
    def __init__(self, w): self.w = w

    def folder(self, page):
        self.w.page_dir(page)  # page must belong to the project
        return self.w.within(self.w.path('reviews', 'reviews') / page, 'approvals')

    def selected_dir(self): return self.w.within(self.w.root / 'selected', 'selected')

    def P(self, p, what='approval data'): return self.w.within(p, what)  # every derived path is resolved and contained

    # ---- approval head ---------------------------------------------------------------------------------------
    def head(self, page):
        p = self.folder(page) / 'CURRENT.json'
        if not p.exists(): return {'revision': 0, 'hash': None, 'status': 'NO_DECISIONS', 'version_id': None}
        h = read_json(p)
        need(isinstance(h, dict) and all(k in h for k in ('hash', 'revision', 'status', 'version_id')) and is_hash(h.get('hash')), 'APPROVAL_CURRENTNESS_FAILED')
        ev = self.event(page, h['hash'])
        need(ev['revision'] == h['revision'] and ev['status'] == h['status'] and ev['version_id'] == h['version_id'], 'APPROVAL_CURRENTNESS_FAILED')
        return h

    def event(self, page, eh):
        need(is_hash(eh), 'APPROVAL_EVENT_ID_INVALID')
        p = self.w.within(self.folder(page) / 'events' / f'{eh}.json', 'event'); need(p.is_file(), 'APPROVAL_HISTORY_CORRUPT')
        ev = read_json(p); need(digest(ev) == eh, 'APPROVAL_HISTORY_CORRUPT'); return ev

    def history(self, page):
        """Walk the event chain from CURRENT back to the first decision; every link is re-verified."""
        out, h = [], self.head(page)['hash']
        while h:
            ev = self.event(page, h); out.append({'event_hash': h, **ev}); h = ev['previous']
        need([e['revision'] for e in out] == list(range(len(out), 0, -1)), 'APPROVAL_HISTORY_CORRUPT')
        return out

    # ---- immutable review versions ---------------------------------------------------------------------------
    def version(self, page, vid):
        need(is_hash(vid), 'INVALID_VERSION_ID')
        p = self.w.within(self.folder(page) / 'versions' / vid, 'version'); need((p / 'VERSION.json').is_file(), 'REVIEW_VERSION_NOT_FOUND')
        v = read_json(p / 'VERSION.json')
        need(digest(v['identity']) == vid and v['identity']['page'] == page and v['identity']['project_id'] == self.w.config['project_id'], 'REVIEW_VERSION_IDENTITY_FAILED')
        need(set(v['files']) == set(VERSION_FILES), 'REVIEW_FILES_INCOMPLETE')
        for n, h in v['files'].items(): need(sha(p / n) == h, 'REVIEW_VERSION_BYTES_CHANGED')
        need(digest(v['checks']) == v['identity']['checks_digest'] and v['checks'] in (classify(sc := read_json(p / 'scene.json'), v['review_policy']), classify(sc, v['review_policy'], earlier=True)), 'REVIEW_CHECKS_CHANGED')
        state = read_json(p / 'state.json')
        need(digest(state) == v['identity']['state_hash'] and sha(p / 'COMPOSITE_400DPI.png') == v['identity']['composite_sha256'] and sha(p / 'lettering.svg') == v['identity']['svg_sha256']
             and v['editor_revision'] == v['identity']['editor_revision'] and v['source_art'] == state['registration']['source'] and state.get('page') == page
             and v['identity']['art_sha256'] == state['registration']['source']['sha256'] and sha(p / 'REVIEW.png') == v['identity'].get('review_sha256')
             and sha(p / 'scene.json') == v['identity'].get('scene_sha256'), 'REVIEW_CONTENT_IDENTITY_FAILED')
        return v, p

    def current_draft(self, page):
        """The page's current lettering draft head, with the artwork/registration currentness checks of the original."""
        d = self.w.page_dir(page); hp = self.w.within(d / 'draft' / 'head.json', 'head'); need(hp.is_file(), 'NO_LETTERING_DRAFT')
        hb = hp.read_bytes(); h = json.loads(hb); s = read_json(self.w.within(d / 'draft' / 'snapshots' / f"{h['hash']}.json", 'snapshot'))
        need(digest(s) == h['hash'], 'STALE_DRAFT_HASH'); reg = s['registration']; art = self.w.within(self.w.path(reg['source']['path'], 'artwork'), 'artwork')
        need(digest(reg) == s['registration_hash'] and art.is_file() and sha(art) == reg['source']['sha256'], 'STALE_ART_OR_REGISTRATION')
        need(s.get('page') == page, 'PAGE_IDENTITY_MISMATCH')
        return h, s, hb

    def prepare(self, page, expected_state_hash, expected_revision):
        h, s, hb = self.current_draft(page)
        need(expected_state_hash == h['hash'] and expected_revision == h['revision'], 'DRAFT_CHANGED_REVIEW_NEW_VERSION')
        out = self.w.within(export_store.locate(self.w.page_dir(page) / 'exports', h['hash']), 'export')
        need((out / 'RECEIPT.json').is_file(), 'SAVE_CHECKPOINT_FIRST: the current draft has no saved preview; use "Save checkpoint + preview" in the editor')
        receipt = export_store.receipt(out); need(receipt is not None, 'SAVED_PREVIEW_INCOMPLETE: save the preview again')
        try: scene = read_json(out / 'scene.json')
        except (OSError, ValueError): scene = None
        need(isinstance(scene, dict), 'SAVED_PREVIEW_INCOMPLETE: save the preview again')
        need(receipt.get('state_hash') == h['hash'] and scene.get('state_hash') == h['hash'] and receipt.get('source_sha256') == s['registration']['source']['sha256']
             and receipt.get('head_revision') == h['revision'], 'EXPORT_VERSION_MISMATCH: this preview belongs to another revision; save the preview again')
        for name in EXPORT_FILES:
            need(name in receipt.get('files', {}) and (out / name).is_file() and sha(out / name).lower() == receipt['files'][name].lower(), 'EXPORT_HASH_MISMATCH: a file of this preview is missing or was changed; save the preview again')
        need(export_store.complete(out, h['hash']) is not None, 'EXPORT_HASH_MISMATCH: an image file in this preview is incomplete; save the preview again')
        checks = classify(scene)
        identity = {'project_id': self.w.config['project_id'], 'page': page, 'state_hash': h['hash'], 'editor_revision': h['revision'], 'art_sha256': s['registration']['source']['sha256'],
                    'composite_sha256': sha(out / 'COMPOSITE_400DPI.png'), 'svg_sha256': sha(out / 'lettering.svg'), 'review_sha256': sha(out / 'REVIEW.png'),
                    'scene_sha256': sha(out / 'scene.json'), 'engine_identity': scene.get('engine_identity'), 'checks_digest': digest(checks)}
        vid = digest(identity); vroot = self.P(self.folder(page) / 'versions'); final = self.P(vroot / vid)
        if final.exists(): v, _ = self.version(page, vid); return {**v, 'version_id': vid, 'approval_head': self.head(page)}
        p = self.P(vroot / (vid + '.staging'))
        if p.exists(): safe_files.move(p, self.P(vroot / f'{vid}.staging.interrupted-{time.time_ns()}'))
        p.mkdir(parents=True)
        for name in EXPORT_FILES:
            atomic(p / name, (out / name).read_bytes()); need(sha(p / name).lower() == receipt['files'][name].lower(), 'STATE_CHANGED_PREPARE_AGAIN')
        export_store.flush(p)
        atomic(p / 'state.json', canonical(s)); atomic(p / 'report.json', canonical({'review_policy': REVIEW_POLICY, 'note': 'no separate validator report in this product core'}))
        need(self.w.within(self.w.page_dir(page) / 'draft' / 'head.json', 'head').read_bytes() == hb, 'STATE_CHANGED_PREPARE_AGAIN')
        v = {'schema': 'SANDWICH_PAGE_REVIEW_VERSION/v1', 'review_policy': REVIEW_POLICY, 'identity': identity, 'editor_revision': h['revision'],
             'files': {q.name: sha(q) for q in p.iterdir() if q.is_file()}, 'checks': checks, 'created_utc': time.time(), 'source_art': s['registration']['source']}
        atomic(p / 'VERSION.json', canonical(v)); safe_files.move(p, final); self.version(page, vid)
        return {**v, 'version_id': vid, 'approval_head': self.head(page)}

    # ---- projection + recovery -------------------------------------------------------------------------------
    def step(self, page, final):
        """The interrupted SELECTED or FINAL step of a page, read and checked. It may only concern this page's two copy files,
        must belong to a decision event that follows the current one, and may only put back what the earlier decision names.
        Anything else is refused (`recover` keeps it aside as evidence and changes nothing: the recorded decision stands)."""
        d = self.final_folder(page) if final else self.folder(page); area = 'final' if final else 'selected'; refuse = ('FINAL' if final else 'APPROVAL') + '_TRANSACTION_CONFLICT: a pending decision step is not authentic or does not fit'
        png, rec = f'{area}/{page}.png', f'{area}/{page}_{"FINAL" if final else "SELECTION"}_RECORD.md'; up = lambda b: hashlib.sha256(b).hexdigest().upper()
        head = self.final_head if final else self.head; event = self.final_event if final else self.event
        def picture(ev):
            c = self.version(page, ev['version_id'])[0]['identity']['composite_sha256']; need(not final or ev['selected_copy_sha256'] == c, refuse); return c
        try:
            q = read_json(self.P(d / 'PROJECTION_PENDING.json')); old, new, now = q['old_head'], q['new_head'], head(page)
            ok = set(q) == {'old_head', 'new_head', 'backups', 'target_hashes', 'absent_targets'} and set(new) == {'revision', 'hash', 'status', 'version_id'} and set(old) >= {'revision', 'hash', 'status', 'version_id'}
            ev = event(page, new['hash']); ok = ok and all(ev[k] == new[k] for k in ('revision', 'status', 'version_id')) and ev['previous'] == old['hash'] and ev['revision'] == old['revision'] + 1 and ev['page'] == page and ev['project_id'] == self.w.config['project_id']
            ok = ok and (now == old or now['hash'] == new['hash']) and set(q['target_hashes']) == {png, rec} and q['target_hashes'][png] == picture(ev)
            ok = ok and isinstance(q['absent_targets'], list) and len(q['absent_targets']) + len(q['backups']) == 2 and set(q['absent_targets']) | set(q['backups']) == {png, rec} and len({*q['backups']} & {*q['absent_targets']}) == 0
            if ok and now['hash'] == new['hash']: ok = q['target_hashes'] == {t: up(b) for t, b in self.outputs(page, final, new['hash']).items()}  # it was committed: it can only complete what that decision makes
            ok = ok and all(b == f"prior_projections/{new['hash']}/" + ('image.png' if t == png else 'record.md') for t, b in q['backups'].items())
            if ok and now['hash'] != new['hash']:  # it would be put back
                was = event(page, old['hash']) if old['hash'] else None
                for t in (png, rec):
                    f = self.P(self.w.root / t); img = self.P(self.w.root / png); here = f.read_bytes() if f.is_file() else None; ok = ok and (here is not None or not f.exists())
                    if t in q['backups']:
                        b = self.P(d / q['backups'][t]).read_bytes(); ok = ok and here is not None and (here == b or up(here) == q['target_hashes'][t] and up(img.read_bytes()) == q['target_hashes'][png])  # the picture is always written first
                        if was is not None: ok = ok and (up(b) == picture(was) if t == png else old['hash'] in b.decode('utf-8'))
                        else: ok = ok and here == b  # a copy without a decision is not brought back by a step
                    else: ok = ok and (here is None or up(here) == q['target_hashes'][t]) and (was is None or len(q['absent_targets']) == 2 and (t == png or here is None or new['hash'] in here.decode('utf-8')) and (t == rec or not self.P(self.w.root / rec).exists() or new['hash'] in self.P(self.w.root / rec).read_text(encoding='utf-8')))  # copies that were missing: only what this step wrote is removed
        except (OSError, ValueError, KeyError, TypeError, AttributeError, RecursionError) as ex:
            if isinstance(ex, OSError) and not isinstance(ex, FileNotFoundError): raise Waiting(self.waiting(page, final, ex)) from None
            raise Refused(refuse) from None
        if not ok: raise Refused(refuse)
        return q

    def waiting(self, page, final, ex):
        what = 'FINAL' if final else 'SELECTED'
        try:
            h = (self.final_head if final else self.head)(page)['hash']
            try: new = read_json(self.P((self.final_folder(page) if final else self.folder(page)) / 'PROJECTION_PENDING.json'))['new_head']['hash']
            except (OSError, ValueError, KeyError, TypeError): new = None
        except (OSError, ValueError): return f'DECISION_COPY_WAITING: an interrupted {what} step of this page must be settled first, and at this moment it cannot be read whether its decision was recorded. ' + problems.explain(ex)
        if h and h == new: t = f'the recorded {what} decision of this page stands as it is and needs no new decision, but an interrupted step of its copy must be settled first. '
        elif h: t = f'the recorded {what} decision of this page stands as it is. An interrupted step of its files must be settled first; a newer decision is not recorded by that step, and the HUMAN can decide again afterwards. ' if new else f'the recorded {what} decision of this page stands as it is, but an interrupted step of its files must be settled first. '
        else: t = f'no {what} decision of this page is recorded. An interrupted step must be taken back first; the HUMAN can decide afterwards. '
        return 'DECISION_COPY_WAITING: ' + t + problems.explain(ex)

    def fresh(self, ok, code, old, event, page, revision, base, vid, status):
        """Refuse a request made on an older state; say so if it only repeats the decision that is recorded."""
        if ok: return
        if old['hash'] and old['status'] == status and old['version_id'] == vid and event(page, old['hash'])['previous'] == base and old['revision'] - 1 == revision: raise Recorded(code + ': a decision for this exact version is already recorded. It stands; this request was not recorded a second time.')
        need(False, code)

    def put_back(self, d, q):
        """Undo a step in the opposite order, so that a stop in the middle leaves a state the step itself passed through."""
        for t in sorted(q['target_hashes'], key=lambda t: t.endswith('.png')):
            dest = self.P(self.w.root / t)
            if t in q['backups']: atomic(dest, self.P(d / q['backups'][t]).read_bytes())
            else: safe_files.remove(dest, True)

    def complete(self, page, d, q, final):
        """A committed step: its copy and record are made whole from the decision itself. Other bytes found there are kept."""
        for t, b in self.outputs(page, final, q['new_head']['hash']).items():
            dest = self.P(self.w.root / t); here = dest.read_bytes() if dest.is_file() else None
            if here == b: continue
            if here is not None: atomic(self.P(d / 'prior_projections' / q['new_head']['hash'] / f'found-{time.time_ns()}{dest.suffix}'), here)
            atomic(dest, b)

    def set_aside(self, d, j): safe_files.move(j, self.P(d / f'REFUSED_{time.time_ns()}.json')); return 'REFUSED'

    def outputs(self, page, final, eh):
        """{path: bytes} of the copy and the record that a decision makes: from its event and its review version alone."""
        ev = (self.final_event if final else self.event)(page, eh); v, p = self.version(page, ev['version_id']); png = (p / 'COMPOSITE_400DPI.png').read_bytes()
        need(hashlib.sha256(png).hexdigest().upper() == v['identity']['composite_sha256'], 'REVIEW_VERSION_BYTES_CHANGED')  # exactly the verified bytes
        return {f'final/{page}.png': png, f'final/{page}_FINAL_RECORD.md': self.record(page, True, eh)} if final else {f'selected/{page}.png': png, f'selected/{page}_SELECTION_RECORD.md': self.record(page, False, eh)}

    def record(self, page, final, eh):
        ev = (self.final_event if final else self.event)(page, eh); v, p = self.version(page, ev['version_id']); i = v['identity']
        if final:
            when = time.strftime('%Y-%m-%d %H:%M UTC', time.gmtime(ev['time_utc']))
            return (
                f"# {page} — FINAL RECORD\n\n**STATUS:** FINAL — separate HUMAN decision\n\n- Project: `{self.w.config['project_id']}`\n- Page: `{page}`\n"
                f"- Final copy SHA-256: `{ev['selected_copy_sha256']}` (byte-preserving copy of the approved SELECTED page)\n- Derived from SELECTED approval event: `{ev['approval_event']}`\n"
                f"- Review version: `{ev['version_id']}`\n- Exact editable draft: `{i['state_hash']}` · Original art SHA-256: `{i['art_sha256']}`\n"
                f"- Approver (as entered): {ev['approver']} · Date: {when}\n- Layout reference (as entered, not verified by the product): {ev['layout_reference']}\n"
                f"- Final QA reference (as entered, not verified by the product): {ev['final_qa_reference']}\n- Supersedes: `{ev['previous'] or 'NONE'}`\n"
                f"- Immutable event: `{eh}` (owner `reviews/{page}/final/CURRENT.json`). The local browser channel is not cryptographic identity.\n").encode('utf-8')
        return (
            f"# {page} — CURRENT SELECTION RECORD\n\n**STATUS:** SELECTED — {'HUMAN PAGE REVIEW APPROVED' if ev['status'] == 'HUMAN_REVIEW_APPROVED' else 'PAGE APPROVAL WITHDRAWN; WORK IN PROGRESS'}\n\n"
            f"- Project: `{self.w.config['project_id']}`\n- Page: `{page}`\n- Selected-copy SHA-256: `{i['composite_sha256']}`\n"
            f"- Selected source: `{(p / 'COMPOSITE_400DPI.png').relative_to(self.w.root).as_posix()}`\n- Exact editable draft: `{i['state_hash']}` (editor revision {v['editor_revision']})\n"
            f"- Original art SHA-256: `{i['art_sha256']}`\n- Approval owner: `reviews/{page}/CURRENT.json`\n- Immutable event: `{eh}`\n"
            f"- Approval scope: HUMAN page review only; NOT a print release and NOT FINAL.\n"
            f"- All previous projection bytes and records retained under reviews/{page}/prior_projections/{eh}/.\n").encode('utf-8')

    def recover(self, page): return self.settle(page, False)
    def recover_final(self, page): return self.settle(page, True)

    def settle(self, page, final):
        """An interrupted step: completed if its decision was recorded, undone if it was not."""
        d = self.final_folder(page) if final else self.folder(page); j = self.P(d / 'PROJECTION_PENDING.json')
        if not j.exists(): return None
        try:
            try: q = self.step(page, final)
            except Refused: return self.set_aside(d, j)
            if (self.final_head if final else self.head)(page)['hash'] == q['new_head']['hash']: self.complete(page, d, q, final); outcome = 'ROLLED_FORWARD'
            else: self.put_back(d, q); outcome = 'ROLLED_BACK'
            safe_files.move(j, self.P(d / f"RECOVERED_{q['new_head']['hash']}.json")); return outcome
        except OSError as ex: raise Waiting(self.waiting(page, final, ex)) from None

    def look(self, page, final):
        """Settle what can be settled now, and say how the copy of the recorded decision is: {output_state, output_note}."""
        try: self.settle(page, final); note = None
        except Waiting as ex: note = said(ex)
        eh = (self.final_head if final else self.head)(page)['hash']
        if note: return {'output_state': 'RECOVERY_REQUIRED', 'output_note': note}
        if not eh: return {'output_state': 'NONE'}
        try: ok = self.intact(page, final, eh)
        except OSError as ex: return {'output_state': 'NOT_CHECKED', 'output_note': problems.explain(ex)}
        return {'output_state': 'COMPLETE'} if ok else {'output_state': 'FAILED', 'output_note': f"The decision is recorded, but its {'FINAL' if final else 'SELECTED'} copy or record is missing or was changed."}

    def intact(self, page, final, eh):
        area = 'final' if final else 'selected'; img, rec = self.P(self.w.root / f'{area}/{page}.png'), self.P(self.w.root / f'{area}/{page}_{"FINAL" if final else "SELECTION"}_RECORD.md'); ev = (self.final_event if final else self.event)(page, eh)
        want = ev['selected_copy_sha256'] if final else self.version(page, ev['version_id'])[0]['identity']['composite_sha256']
        if not (img.is_file() and sha(img) == want and rec.is_file()): return False
        want = self.record(page, final, eh)  # versions before 0.3.1 wrote one word differently
        return rec.read_bytes().replace(b'\r\n', b'\n') in (want, want.replace(b'WITHDRAWN; WORK IN PROGRESS', b'WITHDRAWN; UNDER WORK'))

    def deciding(self, page, final, act):
        """Run one decision. What it returns or raises says whether the decision was recorded: an error never hides a
        recorded decision, and a decision that was not recorded is never reported as one."""
        head = self.final_head if final else self.head; what = 'FINAL' if final else 'SELECTED'; at = []
        try: nh = act(at)
        except Exception as ex:
            if not at:  # nothing was committed yet
                if isinstance(ex, OSError): raise NotRecorded(f'{what}_NOT_RECORDED: no decision was recorded. ' + problems.explain(ex)) from None
                raise
            nh = at[0]
            try: now = head(page)['hash']
            except (OSError, ValueError): raise Unknown('DECISION_STATE_UNKNOWN: whether the decision was recorded cannot be read at this moment. Close the program that uses the project files, press Refresh and look before you decide again. ' + problems.explain(ex)) from None
            if now != nh['hash']:
                try: left = 'The files of the interrupted step did not match the earlier decision, so nothing was put back; the earlier ones are kept in prior_projections and the page shows whether its copy is right.' if self.settle(page, final) == 'REFUSED' else 'The earlier state is in place.'
                except (WorkspaceError, OSError): left = 'A file is in use; the earlier copy is put back as soon as it is free.'
                if isinstance(ex, OSError): raise NotRecorded(f'{what}_NOT_RECORDED: no decision was recorded. {left} ' + problems.explain(ex)) from None
                raise
        try: out = self.look(page, final)
        except Exception as ex: out = {'output_state': 'RECOVERY_REQUIRED', 'output_note': problems.explain(ex)}
        return dict(nh, decision_state='RECORDED', **out)

    def apply(self, page, request, action, actor='HUMAN_UI', fault=None):
        need(actor == 'HUMAN_UI', 'HUMAN_APPROVAL_CHANNEL_REQUIRED')
        return self.deciding(page, False, lambda at: self._apply(page, request, action, fault, at))

    def _apply(self, page, request, action, fault, at):
        self.recover(page); old = self.head(page)
        self.fresh(type(request.get('approval_revision')) is int and request.get('approval_revision') == old['revision'] and request.get('approval_base_hash') == old['hash'], 'STALE_APPROVAL_STATE_RELOAD', old, self.event, page, request.get('approval_revision'), request.get('approval_base_hash'), request.get('version_id'), 'HUMAN_REVIEW_APPROVED' if action == 'APPROVE' else 'WITHDRAWN')
        vid = request.get('version_id'); v, p = self.version(page, vid)
        sel = self.selected_dir(); image = sel / f'{page}.png'; record = sel / f'{page}_SELECTION_RECORD.md'
        if action == 'APPROVE':
            h, s, _ = self.current_draft(page)
            need(h['hash'] == v['identity']['state_hash'] and h['revision'] == v['editor_revision'], 'DRAFT_CHANGED_REVIEW_NEW_VERSION')
            ck = review.advisory(v['checks']); need(not ck['blockers'], 'TECHNICAL_BLOCKERS_REMAIN')
            need(request.get('confirmation') == APPROVE_PHRASE, 'EXPLICIT_PAGE_APPROVAL_REQUIRED')
            must, notes = review.split(ck['warnings']); need(not must or request.get('acknowledge_visual_findings') is True, 'VISUAL_FINDINGS_ACKNOWLEDGMENT_REQUIRED')
            need(image.exists() == record.exists(), 'INCOMPLETE_SELECTION_PROJECTION')
            status = 'HUMAN_REVIEW_APPROVED'
        elif action == 'WITHDRAW':
            need(old['status'] == 'HUMAN_REVIEW_APPROVED' and vid == old['version_id'], 'NO_MATCHING_ACTIVE_APPROVAL')
            need(request.get('confirmation') == WITHDRAW_PHRASE, 'EXPLICIT_WITHDRAWAL_REQUIRED')
            need(image.exists() and record.exists(), 'EXISTING_SELECTION_REQUIRED')  # checked before any event is written
            status = 'WITHDRAWN'
        else: raise WorkspaceError('UNKNOWN_APPROVAL_ACTION')
        event = {'schema': 'SANDWICH_PAGE_APPROVAL_EVENT/v1', 'project_id': self.w.config['project_id'], 'page': page, 'revision': old['revision'] + 1, 'previous': old['hash'],
                 'status': status, 'version_id': vid, 'actor': 'LOCAL_HUMAN_BROWSER_CHANNEL', 'not_cryptographic_identity': True, 'time_utc': time.time(),
                 'visual_findings_acknowledged': must if action == 'APPROVE' else [], **({'findings_acknowledged_not_resolved': True} if action == 'APPROVE' and must else {}), 'validator_waivers': False, 'print_release': False}
        if action == 'APPROVE': event['research_notes_shown'] = notes if request.get('shown') is True else []  # shown is not acknowledged, and neither of them is the approval
        eh = digest(event); d = self.folder(page); atomic(self.P(d / 'events' / f'{eh}.json'), canonical(event))
        nh = {'revision': event['revision'], 'hash': eh, 'status': status, 'version_id': vid}
        archive = self.P(d / 'prior_projections' / eh); archive.mkdir(parents=True, exist_ok=True); backups, absent = {}, []
        root = self.w.root
        for target in (image, record):
            if not target.exists():
                need(action == 'APPROVE', 'EXISTING_SELECTION_REQUIRED'); absent.append(target.relative_to(root).as_posix()); continue
            backup = archive / ('image.png' if target == image else 'record.md'); atomic(backup, target.read_bytes()); backups[target.relative_to(root).as_posix()] = backup.relative_to(d).as_posix()
        files = self.outputs(page, False, eh); composite, text = files[f'selected/{page}.png'], files[f'selected/{page}_SELECTION_RECORD.md']
        targets = {t: hashlib.sha256(x).hexdigest().upper() for t, x in files.items()}
        journal = self.P(d / 'PROJECTION_PENDING.json')
        atomic(journal, canonical({'old_head': old, 'new_head': nh, 'backups': backups, 'target_hashes': targets, 'absent_targets': absent}))
        at.append(nh)
        atomic(image, composite)  # as the original: withdrawal keeps (re-projects) the same selected copy
        if fault: fault('after_image')
        atomic(record, text)
        need(journal.exists() and read_json(journal)['new_head'] == nh, 'APPROVAL_TRANSACTION_CONFLICT')  # another writer must not have taken over
        atomic(self.P(d / 'CURRENT.json'), canonical(nh))  # the decision is recorded here
        if fault: fault('after_head')
        return nh

    # ---- read model ------------------------------------------------------------------------------------------
    def status(self, page):
        now = self.look(page, False); h = self.head(page); out = {**h, 'print_ready': False, 'decision_state': 'RECORDED' if h['hash'] else 'NONE', **now}
        try: draft, _, _ = self.current_draft(page); out['current_draft'] = {'state_hash': draft['hash'], 'revision': draft['revision']}
        except WorkspaceError as ex: draft = None; out['current_draft'] = {'error': said(ex)}
        if h['version_id']:
            v, _ = self.version(page, h['version_id'])
            out.update(approved_state_hash=v['identity']['state_hash'], approved_editor_revision=v['editor_revision'], approved_art_sha256=v['identity']['art_sha256'])
            out['newer_working_version'] = bool(draft) and draft['hash'] != v['identity']['state_hash']
            art_ok = False
            try:
                art = self.w.within(self.w.path(v['source_art']['path'], 'artwork'), 'artwork'); art_ok = art.is_file() and sha(art) == v['identity']['art_sha256']
            except WorkspaceError: pass
            out['source_still_current'] = art_ok  # a recorded decision stays historical fact even if its source later changes
            try: out['selected_copy_intact'] = self.intact(page, False, h['hash'])
            except OSError: out['selected_copy_intact'] = None  # a file is in use: not known now
        return out

    def versions(self, page):
        vroot = self.folder(page) / 'versions'
        return sorted((self.version(page, x.name)[0] | {'version_id': x.name} for x in vroot.iterdir() if is_hash(x.name)), key=lambda v: v['created_utc']) if vroot.is_dir() else []

    # ---- FINAL -------------------------------------------------------------------------------------------
    # The original defines FINAL only as a documented, manual HUMAN decision (no code writer): the publication master
    # is a byte-preserving copy of the approved SELECTED page, recorded with the approver, date and the source it
    # derives from, plus a "Supersedes" trail; SELECTED is never FINAL by implication; there is no FINAL withdrawal.
    # This generic writer keeps exactly that: a separate explicit HUMAN decision that may only copy the currently
    # active, verified SELECTED approval. Final-production prerequisites the product cannot check (layout approval,
    # final QA) are optional references entered by the HUMAN, marked as not
    # verified by the product. One that was left out is recorded as not given; nothing claims print readiness.
    def final_folder(self, page): return self.P(self.folder(page) / 'final')
    def final_dir(self): return self.w.within(self.w.root / 'final', 'final')

    def final_head(self, page):
        p = self.final_folder(page) / 'CURRENT.json'
        if not p.exists(): return {'revision': 0, 'hash': None, 'status': 'NO_FINAL', 'version_id': None}
        h = read_json(p); need(isinstance(h, dict) and is_hash(h.get('hash')), 'FINAL_CURRENTNESS_FAILED')
        ev = self.final_event(page, h['hash'])
        need(ev['revision'] == h['revision'] and ev['status'] == h['status'] and ev['version_id'] == h['version_id'], 'FINAL_CURRENTNESS_FAILED')
        return h

    def final_event(self, page, eh):
        need(is_hash(eh), 'FINAL_EVENT_ID_INVALID')
        p = self.w.within(self.final_folder(page) / 'events' / f'{eh}.json', 'final event'); need(p.is_file(), 'FINAL_HISTORY_CORRUPT')
        ev = read_json(p); need(digest(ev) == eh, 'FINAL_HISTORY_CORRUPT'); return ev

    def final_history(self, page):
        out, h = [], self.final_head(page)['hash']
        while h:
            ev = self.final_event(page, h); out.append({'event_hash': h, **ev}); h = ev['previous']
        need([e['revision'] for e in out] == list(range(len(out), 0, -1)), 'FINAL_HISTORY_CORRUPT')
        return out

    def appoint_final(self, page, request, actor='HUMAN_UI', fault=None):
        need(actor == 'HUMAN_UI', 'HUMAN_APPROVAL_CHANNEL_REQUIRED')
        return self.deciding(page, True, lambda at: self._appoint_final(page, request, fault, at))

    def _appoint_final(self, page, request, fault, at):
        self.recover(page); self.recover_final(page); old = self.final_head(page)
        self.fresh(type(request.get('final_revision')) is int and request.get('final_revision') == old['revision'] and request.get('final_base_hash') == old['hash'], 'STALE_FINAL_STATE_RELOAD', old, self.final_event, page, request.get('final_revision'), request.get('final_base_hash'), request.get('version_id'), 'FINAL_APPOINTED')
        ah = self.head(page)
        need(ah['status'] == 'HUMAN_REVIEW_APPROVED', 'ACTIVE_SELECTED_APPROVAL_REQUIRED')
        need(request.get('version_id') == ah['version_id'] and request.get('approval_event') == ah['hash'], 'FINAL_MUST_MATCH_CURRENT_SELECTED')
        v, p = self.version(page, ah['version_id'])
        image = self.selected_dir() / f'{page}.png'
        selected_bytes = image.read_bytes() if image.is_file() else b''
        need(hashlib.sha256(selected_bytes).hexdigest().upper() == v['identity']['composite_sha256'], 'SELECTED_COPY_CHANGED')
        art = self.w.within(self.w.path(v['source_art']['path'], 'artwork'), 'artwork')
        need(art.is_file() and sha(art) == v['identity']['art_sha256'], 'STALE_ART_OR_REGISTRATION')
        need(request.get('confirmation') in FINAL_PHRASES, 'EXPLICIT_FINAL_DECISION_REQUIRED')
        refs, given = final_references(request)
        selected_copy = v['identity']['composite_sha256']
        if old['hash']: need(self.final_event(page, old['hash'])['selected_copy_sha256'] != selected_copy, 'FINAL_ALREADY_RECORDED_FOR_THIS_SELECTED_COPY')
        event = {'schema': 'SANDWICH_PAGE_FINAL_EVENT/v1', 'project_id': self.w.config['project_id'], 'page': page, 'revision': old['revision'] + 1, 'previous': old['hash'],
                 'status': 'FINAL_APPOINTED', 'version_id': ah['version_id'], 'approval_event': ah['hash'], 'selected_copy_sha256': selected_copy,
                 'state_hash': v['identity']['state_hash'], 'art_sha256': v['identity']['art_sha256'], 'supersedes': old['hash'],
                 **refs, 'references_given': given,
                 'references_verified_by_product': False, 'actor': 'LOCAL_HUMAN_BROWSER_CHANNEL', 'not_cryptographic_identity': True, 'time_utc': time.time(),
                 'scope': 'FINAL_PAGE_HUMAN_DECISION'}
        eh = digest(event); d = self.final_folder(page); atomic(self.P(d / 'events' / f'{eh}.json'), canonical(event))
        nh = {'revision': event['revision'], 'hash': eh, 'status': 'FINAL_APPOINTED', 'version_id': ah['version_id']}
        fdir = self.final_dir(); fimg = fdir / f'{page}.png'; frec = fdir / f'{page}_FINAL_RECORD.md'; root = self.w.root
        archive = self.P(d / 'prior_projections' / eh); archive.mkdir(parents=True, exist_ok=True); backups, absent = {}, []
        for target in (fimg, frec):
            if not target.exists(): absent.append(target.relative_to(root).as_posix()); continue
            backup = archive / ('image.png' if target == fimg else 'record.md'); atomic(backup, target.read_bytes()); backups[target.relative_to(root).as_posix()] = backup.relative_to(d).as_posix()
        files = self.outputs(page, True, eh); text = files[f'final/{page}_FINAL_RECORD.md']; targets = {t: hashlib.sha256(x).hexdigest().upper() for t, x in files.items()}
        journal = self.P(d / 'PROJECTION_PENDING.json')
        atomic(journal, canonical({'old_head': old, 'new_head': nh, 'backups': backups, 'target_hashes': targets, 'absent_targets': absent}))
        at.append(nh)
        atomic(fimg, selected_bytes)
        if fault: fault('after_image')
        atomic(frec, text)
        need(journal.exists() and read_json(journal)['new_head'] == nh, 'FINAL_TRANSACTION_CONFLICT')
        atomic(self.P(d / 'CURRENT.json'), canonical(nh))  # the decision is recorded here
        if fault: fault('after_head')
        return nh

    def final_status(self, page):
        now = self.look(page, True); h = self.final_head(page); out = dict(h, decision_state='RECORDED' if h['hash'] else 'NONE', **now)
        if h['hash']:
            ev = self.final_event(page, h['hash']); out.update({k: ev[k] for k in ('selected_copy_sha256', 'approval_event', 'state_hash', 'approver', 'time_utc', 'supersedes')})
            try: out['final_copy_intact'] = self.intact(page, True, h['hash'])
            except OSError: out['final_copy_intact'] = None  # a file is in use: not known now
            cur = self.selected_dir() / f'{page}.png'
            try: out['matches_current_selected'] = cur.is_file() and sha(cur) == ev['selected_copy_sha256'] and self.head(page)['status'] == 'HUMAN_REVIEW_APPROVED'
            except OSError: out['matches_current_selected'] = None
            out['selected_status_now'] = self.head(page)['status']
        return out

    def brief(self, page):
        """Cheap per-page decision summary for the Pages list (full verification happens in the page view)."""
        waits = False
        for final in (False, True):
            try: self.settle(page, final)
            except Waiting: waits = True  # what is recorded is shown as recorded
        h = self.head(page); f = self.final_head(page); newer = False
        if h['version_id']:
            ident = read_json(self.P(self.folder(page) / 'versions' / h['version_id'] / 'VERSION.json'))['identity']
            hp = self.w.within(self.w.page_dir(page) / 'draft' / 'head.json', 'head')
            newer = hp.is_file() and read_json(hp)['hash'] != ident['state_hash']
        fin_ok = False
        if f['hash']:
            try: fin_ok = self.intact(page, True, f['hash'])
            except OSError: fin_ok = True  # recorded; its copy is in use and cannot be checked now
        state = 'FINAL' if fin_ok else 'SELECTED' if h['status'] == 'HUMAN_REVIEW_APPROVED' else 'WORKING'
        return {'review_state': state, 'selected': h['status'], 'final': f['status'], 'newer_working_version': newer, **({'recovery_required': True} if waits else {})}
