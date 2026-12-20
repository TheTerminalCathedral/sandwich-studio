"""Decision requests: an agent asks, the HUMAN answers in the Studio browser.

An agent prepares everything and files a request bound to the exact thing to decide (project, page, version, hashes,
story proposal, work order). Filing it decides nothing. The HUMAN sees exactly that thing in the Inbox and answers
with one confirmation; the same validators as the normal buttons run again at that moment, so anything that changed
since makes the request STALE. The outcome records how it was decided. No command can answer a request."""
import contextlib, hashlib, json, os, re, secrets, time
from sandwich_lettering.english import said
from . import problems, approvals as ap, story as story_mod, work_orders as wo_mod, workspace as ws

SCHEMA = 'SANDWICH_DECISION_REQUEST/v1'
ID = re.compile(r'^DR-[0-9]{4}-[0-9A-F]{8}$')
KINDS = {'PAGE_SELECT': 'approve this exact page version as SELECTED', 'PAGE_WITHDRAW': 'withdraw the active SELECTED approval', 'PAGE_FINAL': 'appoint this exact SELECTED page as FINAL',
         'STORY_APPOINT': 'appoint this story proposal as the project story source', 'WORK_ORDER_AUTHORIZE': 'authorize this work order', 'WORK_ORDER_ACCEPT': 'accept this work order result as a candidate',
         'WORK_ORDER_REJECT': 'reject this work order', 'LETTERING_UNLOCK': 'unlock this lettering property', 'DOCUMENT_APPOINT': 'appoint this document version as CURRENT', 'PAGE_NUMBERING': 'confirm this new book page numbering', 'REFERENCE_RULING': 'record this ruling on a reference file',
         'DIALOGUE_REVISION': 'apply this page dialogue revision as a new draft'}
ATTESTATION = 'CONFIRMED_IN_A_NATIVE_WINDOW_FOR_THIS_EXACT_DECISION; a safeguard, not proof of identity'
_ON_COMMIT = []  # local in-process wakeup listeners (issue #67); never crosses network or grants authority


def _fire_commit(kind, rid, answer, at):
    for fn in list(_ON_COMMIT):
        try: fn(kind, rid, answer, at)
        except Exception: pass
MAX_OPEN = 20
# A batch: one HUMAN confirmation, in one window, of an exact displayed selection. Every item is answered on its own as
# before (checked again at that moment, with its own outcome); the batch record says what was selected and what came of it.
BATCH_SCHEMA = 'SANDWICH_DECISION_BATCH/v1'
BATCH_ID = re.compile(r'^DB-[0-9]{4}-[0-9A-F]{8}$')
MAX_BATCH = 20
ON_ITS_OWN = {'PAGE_FINAL': 'FINAL is a separate decision about one page: confirm it on its own.',
              'STORY_APPOINT': 'A story source changes what every page is checked against: read its differences and confirm it on its own.',
              'WORK_ORDER_ACCEPT': 'Accepting a result depends on looking at the result first: confirm it on its own.',
              'PAGE_NUMBERING': 'A new numbering moves pages: confirm it on its own.',
              'LETTERING_UNLOCK': 'An unlock is confirmed on its own.',
              'DIALOGUE_REVISION': 'A dialogue revision changes the page draft: review the dialogue diff and confirm it on its own.'}
DIRECT = ('DOCUMENT_APPOINT', 'REFERENCE_RULING', 'PAGE_NUMBERING')  # what the HUMAN may decide directly, without a request first


def subject(r):
    """What a decision is about. Two decisions about the same thing depend on each other: never in one batch."""
    k, f = r['kind'], r['facts']
    if k in ('PAGE_SELECT', 'PAGE_WITHDRAW', 'PAGE_FINAL', 'LETTERING_UNLOCK', 'DIALOGUE_REVISION'): return 'page:' + str(f.get('page'))
    if k == 'DOCUMENT_APPOINT': return 'document:' + str(f.get('document'))
    if k.startswith('WORK_ORDER_'): return 'work-order:' + str(f.get('id'))
    if k == 'REFERENCE_RULING': return f"reference:{f.get('entity')}:{f.get('role')}"  # a ruling is bound to its own slot (issue #63); a file in two slots is still checked per request
    return k  # the numbering and the story each form one chain: one at a time


def confirmed(root, rid, kind, facts):
    """Is `rid` a decision request of this kind, intact, whose facts include exactly these values, that the HUMAN
    confirmed (or whose confirmation is being carried out)? For records that say they rest on a HUMAN decision."""
    from pathlib import Path
    if not (isinstance(rid, str) and ID.match(rid)): return False
    d = Path(root) / 'reviews' / 'decision-requests' / rid
    try:
        r = ws.read_json(d / 'REQUEST.json'); pid = ws.read_json(Path(root) / 'sandwich-project.json').get('project_id')
        if not (r.get('kind') == kind and r.get('project_id') == pid and ws.digest({k: v for k, v in r.items() if k != 'request_sha256'}) == r.get('request_sha256') and all(r['facts'].get(k) == v for k, v in facts.items())): return False
        if (d / 'OUTCOME.json').is_file(): o = ws.read_json(d / 'OUTCOME.json'); return o.get('request_sha256') == r['request_sha256'] and o.get('answer') == 'CONFIRMED'
        if (d / 'INTENT.json').is_file():
            it = ws.read_json(d / 'INTENT.json')
            return it.get('request_sha256') == r['request_sha256'] and it.get('answer', 'CONFIRM') == 'CONFIRM'
        return False
    except (OSError, ValueError, KeyError, TypeError, AttributeError): return False


class DecisionError(ValueError):
    pass


def need(ok, code):
    if not ok: raise DecisionError(code)


def seen(r, body): return body.get('looked') is True or r['kind'] in ('PAGE_SELECT', 'PAGE_FINAL') and body.get('shown') is True  # the Studio showed the picture of exactly this version


class Decisions:
    def __init__(self, w, A): self.w, self.A = w, A; self.base = w.root / 'reviews' / 'decision-requests'

    def dir(self, rid):
        need(isinstance(rid, str) and ID.match(rid) is not None, 'DECISION_ID_INVALID'); d = self.w.within(self.base / rid, 'decision request'); need((d / 'REQUEST.json').is_file(), 'DECISION_NOT_FOUND'); return d

    def request(self, rid):
        r = ws.read_json(self.dir(rid) / 'REQUEST.json'); need(r.get('schema') == SCHEMA and r['id'] == rid and r['project_id'] == self.w.config['project_id'], 'DECISION_CORRUPT')
        need(ws.digest({k: v for k, v in r.items() if k != 'request_sha256'}) == r['request_sha256'], 'DECISION_CORRUPT'); return r

    # ---- what exactly would be decided (recomputed at every look and again at the answer) ----
    def facts(self, kind, args):
        need(kind in KINDS, 'DECISION_KIND_UNKNOWN: ' + ', '.join(KINDS)); page = args.get('page')
        if kind in ('PAGE_SELECT', 'PAGE_WITHDRAW', 'PAGE_FINAL'):
            st, fin = self.A.status(page), self.A.final_status(page)
            if kind == 'PAGE_SELECT':
                v, _ = self.A.version(page, args.get('version_id')); d = st['current_draft']
                need(d.get('state_hash') == v['identity']['state_hash'] and d.get('revision') == v['editor_revision'], 'DRAFT_CHANGED_REVIEW_NEW_VERSION'); need(not ap.review.advisory(v['checks'])['blockers'], 'TECHNICAL_BLOCKERS_REMAIN')
                need(not (st['status'] == 'HUMAN_REVIEW_APPROVED' and st['version_id'] == args['version_id']), 'ALREADY_SELECTED')
                return {'page': page, 'version_id': args['version_id'], 'editor_revision': v['editor_revision'], 'state_hash': v['identity']['state_hash'], 'composite_sha256': v['identity']['composite_sha256'], 'art_sha256': v['identity']['art_sha256'],
                        'warnings': [[f['level'], f['code'], f.get('objects') or []] for f in v['checks']['warnings']], 'approval_revision': st['revision'], 'approval_hash': st['hash']}
            need(st['status'] == 'HUMAN_REVIEW_APPROVED', 'ACTIVE_SELECTED_APPROVAL_REQUIRED')
            base = {'page': page, 'version_id': st['version_id'], 'editor_revision': st['approved_editor_revision'], 'state_hash': st['approved_state_hash'], 'approval_revision': st['revision'], 'approval_hash': st['hash']}
            if kind == 'PAGE_WITHDRAW': return base
            need(st['output_state'] not in ('RECOVERY_REQUIRED', 'NOT_CHECKED'), 'DECISION_COPY_WAITING: ' + str(st.get('output_note'))); need(st['source_still_current'] and st['selected_copy_intact'], 'SELECTED_COPY_OR_SOURCE_CHANGED'); need(not (fin['status'] == 'FINAL_APPOINTED' and fin['matches_current_selected']), 'FINAL_ALREADY_RECORDED_FOR_THIS_SELECTED_COPY')
            return dict(base, final_revision=fin['revision'], final_hash=fin['hash'])
        if kind == 'STORY_APPOINT':
            v = self.w.story_versions(); need(v is not None, 'NO_STORY_PROPOSALS'); p = next((x for x in v['proposals'] if x['proposal_id'] == args.get('proposal_id')), None); need(p is not None, 'STORY_PROPOSAL_MISSING')
            need(p['state'] == 'PROPOSED_NOT_APPOINTED', 'STORY_PROPOSAL_NOT_APPOINTABLE: ' + p['state'])
            return {'proposal_id': p['proposal_id'], 'title': p['manifest']['project_title'], 'draft': [p['manifest']['draft_id'], p['manifest']['handoff_version']], 'base_version': v['current'] and v['current']['version_id'],
                    'diff_sha256': ws.digest(p['diff']), 'consequences': p['consequences']}
        if kind == 'DOCUMENT_APPOINT':
            from . import documents as doc_mod
            S = doc_mod.Store(self.w.root); doc = args.get('document'); m = S.document(doc); v = S.version(doc, args.get('version_id')); cur = S.current(doc)
            need(not (cur and cur['version_id'] == v['version_id'] and cur['by'] == 'HUMAN_DECISION'), 'DOCUMENT_VERSION_ALREADY_CURRENT')  # an imported label may be confirmed
            return {'document': doc, 'title': m['title'], 'type': m['type'], 'version_id': v['version_id'], 'label': v['label'], 'content_sha256': v['content_sha256'],
                    'base_current': cur and cur['version_id'], 'confirms_imported_label': bool(cur and cur['version_id'] == v['version_id']), 'pages_that_would_change': doc_mod.consequences(self.w.root, doc, v['version_id'])['pages_that_would_change']}
        if kind == 'PAGE_NUMBERING':
            from . import numbering
            return numbering.facts(self.w, args.get('proposal'))
        if kind == 'REFERENCE_RULING':
            from . import library
            return library.facts(self.w, args)
        if kind.startswith('WORK_ORDER_'):
            O = wo_mod.Orders(self.w); s = O.show(args.get('id')); allowed = {'WORK_ORDER_AUTHORIZE': ('PREPARED', 'REVIEWED'), 'WORK_ORDER_ACCEPT': ('VALIDATED',), 'WORK_ORDER_REJECT': ('PREPARED', 'REVIEWED', 'AUTHORIZED', 'RESULT_READY', 'VALIDATED')}[kind]
            need(s['state'] in allowed, f"WORK_ORDER_STATE_IS_{s['state']}"); need(kind == 'WORK_ORDER_REJECT' or s['currentness']['current'], 'STALE_WORK_ORDER_SOURCE')
            if kind == 'WORK_ORDER_ACCEPT': need(not O.result_drift(args['id']), 'RESULT_FILES_CHANGED_AFTER_SUBMISSION')
            avail_panels = []
            if kind == 'WORK_ORDER_ACCEPT':
                pg_id = s['order']['scope'].get('page')
                if pg_id and pg_id in self.w.page_ids():
                    try:
                        pboxes = (ws.read_json(self.w.page_dir(pg_id) / 'PAGE_SPEC.json').get('panels') or [])
                        avail_panels = [p['id'] for p in pboxes if isinstance(p, dict) and p.get('id')]
                    except (OSError, ValueError): pass
                if not avail_panels and s['order']['scope'].get('book_page'):
                    try:
                        from . import production
                        prep = production.prepare(self.w, s['order']['scope']['book_page'])
                        comp = (prep.get('composition') or {}).get('panels') or []
                        avail_panels = [p['id'] for p in comp if isinstance(p, dict) and p.get('id')]
                        if not avail_panels:
                            n_panels = (((prep.get('page_map') or {}).get('row') or {}).get('panels')) or 0
                            if isinstance(n_panels, int) and 0 < n_panels <= 24:
                                avail_panels = [f'P{i}' for i in range(1, n_panels + 1)]
                    except Exception: pass
            return {'id': args['id'], 'operation': s['order']['operation'], 'page': s['order']['scope']['page'], 'order_sha256': s['order']['order_sha256'], 'state': s['state'], 'result_files': (s['result'] or {}).get('files'), **({'available_panels': avail_panels} if avail_panels else {})}
        if kind == 'DIALOGUE_REVISION':
            from . import dialogue_revisions as dr_mod
            prop = dr_mod.show_proposal(self.w, args.get('page'), args.get('proposal_id'))
            h = self.w.page(args['page'])['lettering']['head']
            need(h is not None and h['hash'] == prop['base_head'] and h['revision'] == prop['base_revision'], 'DRAFT_CHANGED_SINCE_PROPOSAL')
            return {'page': args['page'], 'proposal_id': prop['proposal_id'], 'proposal_sha256': prop['proposal_sha256'], 'base_head': prop['base_head'], 'base_revision': prop['base_revision'], 'diff': prop['diff'], 'note': prop.get('note')}
        d = self.w.page_dir(page); h = ws.read_json(d / 'draft' / 'head.json'); s = self.w._snapshot(d, h['hash']); b = next((b for b in s['balloons'] if b['id'] == args.get('balloon_id')), None)
        need(b is not None, 'BALLOON_NOT_FOUND'); need(b['locks'].get(args.get('component')) is True, 'COMPONENT_IS_NOT_LOCKED')
        return {'page': page, 'balloon_id': b['id'], 'component': args['component'], 'text': b['text'], 'head': h['hash'], 'revision': h['revision']}

    def create(self, kind, args, requested_by, note=None, direct=False, depends_on=None):
        """direct: the HUMAN decides it now (see direct()): never folded into an agent's open request, never held back by the limit."""
        need(note is None or (isinstance(note, str) and len(note) <= 500 and note.isprintable()), 'DECISION_NOTE_INVALID: one line, up to 500 characters')
        need(isinstance(args, dict) and all(isinstance(v, str) and len(v) <= 200 for v in args.values()), 'DECISION_ARGUMENTS_INVALID'); f = self.facts(kind, args)
        dep_sha = None
        if depends_on is not None:
            need(isinstance(depends_on, str) and ID.match(depends_on) is not None, 'DEPENDS_ON_INVALID: give a decision request id')
            dep = self.show(depends_on)
            need(dep['state'] in ('OPEN', 'CONFIRMED'), f"PREREQUISITE_DECISION_INVALID: {depends_on} is {dep['state']}")
            dep_sha = dep['request']['request_sha256']
        now = [] if direct else self.list(); need(direct or sum(x['state'] == 'OPEN' for x in now) < MAX_OPEN, 'TOO_MANY_OPEN_REQUESTS: the HUMAN must answer or decline some first')
        for x in now:  # the same open question is not asked twice
            if x['state'] == 'OPEN' and x['request']['kind'] == kind and x['request']['facts'] == f and x['request'].get('depends_on') == depends_on: return self.show(x['request']['id'])
        rid = f'DR-{len(self.ids()) + 1:04d}-{secrets.token_hex(4).upper()}'
        r = {'schema': SCHEMA, 'id': rid, 'project_id': self.w.config['project_id'], 'kind': kind, 'question': KINDS[kind], 'args': args, 'facts': f, 'requested_by': requested_by, 'note': (note or None), 'created_utc': time.time(),
             **({'depends_on': depends_on, 'depends_on_sha256': dep_sha} if depends_on else {})}
        r['request_sha256'] = ws.digest(r); ap.atomic(self.w.within(self.base / rid / 'REQUEST.json', 'decision request'), ws.canonical(r)); return self.show(rid)

    def ids(self): return sorted(p.name for p in self.base.iterdir() if ID.match(p.name) and (p / 'REQUEST.json').is_file()) if self.base.is_dir() else []

    def show(self, rid):
        r = self.request(rid); op = self.dir(rid) / 'OUTCOME.json'
        if op.is_file(): o = ws.read_json(op); need(o.get('request_sha256') == r['request_sha256'], 'DECISION_CORRUPT'); return {'request': r, 'state': o['answer'], 'outcome': o}
        if (self.dir(rid) / 'INTENT.json').is_file(): return {'request': r, 'state': 'INTERRUPTED', 'outcome': None, 'stale_reason': self.effect(r) or 'The answer was interrupted while it was carried out. Look at the page, story or work order itself: it shows whether it took effect.'}
        try: now = self.facts(r['kind'], r['args']); state, why = ('OPEN', None) if now == r['facts'] else ('STALE', 'What you are asked to decide has changed since the request was made.')
        except Exception as ex: state, why = 'STALE', said(ex)[:200]
        return {'request': r, 'state': state, 'outcome': None, 'stale_reason': why}

    def effect(self, r):
        """For an interrupted answer about a page: what the page's own decision history says."""
        if r['kind'] == 'LETTERING_UNLOCK':
            try:
                if (self.w.page_dir(r['facts']['page']) / 'draft' / 'commit.next.json').exists(): return 'The unlock was interrupted between two files. It is completed or taken back as a whole when the page is next opened. Do not ask for it again before that.'
                done = any((e.get('provenance') or {}).get('decision_request') == r['id'] for e in self.w.history(r['facts']['page'])); return 'The unlock is recorded in the page history; only the answer of this request was not filed. Do not ask for it again.' if done else 'The unlock was taken back as a whole. The property is still locked.'
            except (OSError, ValueError, KeyError, TypeError, AttributeError): return None
        if r['kind'] not in ('PAGE_SELECT', 'PAGE_WITHDRAW', 'PAGE_FINAL'): return None
        f = r['facts']; final = r['kind'] == 'PAGE_FINAL'
        try: done = any(e['previous'] == f['final_hash' if final else 'approval_hash'] and e['version_id'] == f['version_id'] and e['status'] == {'PAGE_SELECT': 'HUMAN_REVIEW_APPROVED', 'PAGE_WITHDRAW': 'WITHDRAWN', 'PAGE_FINAL': 'FINAL_APPOINTED'}[r['kind']] for e in (self.A.final_history if final else self.A.history)(f['page']))
        except (OSError, ValueError, KeyError, TypeError): return None
        return 'The decision is recorded on the page; only the answer of this request was not filed. Do not ask for it again.' if done else 'The answer was interrupted before the decision was recorded. No decision was made by it.'

    def list(self):
        out = []
        with self.w.reading():  # the library is read once for all requests, not once for each (issue #65)
            for rid in self.ids():
                try: out.append(self.show(rid))
                except Exception as ex: out.append({'request': {'id': rid, 'kind': 'UNREADABLE', 'facts': {}, 'question': ''}, 'state': 'DAMAGED', 'outcome': None, 'stale_reason': said(ex)[:200]})
        return out

    # ---- the HUMAN answer (the server has already checked browser session, origin and the unlocked decision token) ----
    def check(self, body):
        """Refuse what cannot be answered before the HUMAN is asked in the window."""
        s = self.show(body.get('id')); r = s['request']; need(body.get('request_sha256') == r['request_sha256'], 'DECISION_RELOAD'); ans = body.get('answer')
        allowed_ans = ('CONFIRM', 'DECLINE', 'REQUEST_CHANGES') if r['kind'] == 'WORK_ORDER_ACCEPT' else ('CONFIRM', 'DECLINE')
        need(ans in allowed_ans, 'DECISION_ANSWER_INVALID')
        need(s['state'] in ('OPEN', 'STALE') if ans == 'DECLINE' else s['state'] == 'OPEN', 'DECISION_IS_' + s['state']); need(ans == 'DECLINE' or seen(r, body), 'LOOK_AT_IT_FIRST')
        if ans == 'CONFIRM' and r.get('depends_on'):
            dep = self.show(r['depends_on'])
            need(dep['request']['request_sha256'] == r.get('depends_on_sha256'), 'PREREQUISITE_DECISION_CHANGED: ' + r['depends_on'])
            need(dep['state'] == 'CONFIRMED', f"PREREQUISITE_DECISION_NOT_CONFIRMED: confirm {r['depends_on']} first (currently {dep['state']})")
        need(body.get('reason') is None or (isinstance(body['reason'], str) and len(body['reason']) <= 200 and body['reason'].isprintable()), 'REASON_INVALID: one line, up to 200 characters')
        if ans == 'REQUEST_CHANGES':
            for k in ('preserve', 'change'):
                v = body.get(k); need(v is None or (isinstance(v, str) and len(v) <= 500 and v.isprintable()), f'REVISION_NOTE_INVALID: {k} must be one line, up to 500 characters')
            wo_mod.validate_revision_scope(body.get('revision_scope'))
        return r

    def answer(self, body, unlock=None, via=None):
        """`via` is set by the Studio itself, never by the browser: {'batch': id} or {'direct': True}."""
        rid = body.get('id'); s = self.show(rid); r, f = s['request'], s['request']['facts']; need(body.get('request_sha256') == r['request_sha256'], 'DECISION_RELOAD'); ans = body.get('answer')
        allowed_ans = ('CONFIRM', 'DECLINE', 'REQUEST_CHANGES') if r['kind'] == 'WORK_ORDER_ACCEPT' else ('CONFIRM', 'DECLINE')
        need(ans in allowed_ans, 'DECISION_ANSWER_INVALID')
        need(s['state'] in ('OPEN', 'STALE') if ans == 'DECLINE' else s['state'] == 'OPEN', 'DECISION_IS_' + s['state']); result = None
        if ans == 'CONFIRM' and r.get('depends_on'):
            dep = self.show(r['depends_on'])
            need(dep['request']['request_sha256'] == r.get('depends_on_sha256'), 'PREREQUISITE_DECISION_CHANGED: ' + r['depends_on'])
            need(dep['state'] == 'CONFIRMED', f"PREREQUISITE_DECISION_NOT_CONFIRMED: confirm {r['depends_on']} first (currently {dep['state']})")
        if ans in ('CONFIRM', 'REQUEST_CHANGES'):
            need(seen(r, body), 'LOOK_AT_IT_FIRST'); intent = self.w.within(self.dir(rid) / 'INTENT.json', 'decision intent')
            try: ap.atomic(intent, ws.canonical({'request_sha256': r['request_sha256'], 'answer': ans, 'at': time.time()}))
            except OSError as ex: raise ap.NotRecorded('DECISION_NOT_RECORDED: no decision was recorded. ' + problems.explain(ex)) from None
            try:
                if ans == 'REQUEST_CHANGES':
                    O = wo_mod.Orders(self.w)
                    rs = wo_mod.validate_revision_scope(body.get('revision_scope'))
                    result = O.human({'id': f['id'], 'order_sha256': f['order_sha256'], 'operation': 'REQUEST_CHANGES', 'preserve': body.get('preserve') or '', 'change': body.get('change') or '', 'reason': body.get('reason') or '', **({'revision_scope': rs} if rs is not None else {})})['event']
                else:
                    result = self._carry_out(r['kind'], f, body, unlock, rid)
            except ValueError as ex:
                if not hasattr(ex, 'decision_state') and self.took_effect(r['kind'], f): ex.decision_state = 'UNKNOWN'
                if getattr(ex, 'decision_state', 'NOT_RECORDED') == 'NOT_RECORDED':  # refused by its own check, or not recorded: nothing was decided
                    with contextlib.suppress(OSError): intent.unlink()
                raise
        ans_label = 'CONFIRMED' if ans == 'CONFIRM' else 'CHANGES_REQUESTED' if ans == 'REQUEST_CHANGES' else 'DECLINED'
        rs_saved = wo_mod.validate_revision_scope(body.get('revision_scope')) if ans == 'REQUEST_CHANGES' else None
        o = {'schema': 'SANDWICH_DECISION_OUTCOME/v1', 'request_sha256': r['request_sha256'], 'answer': ans_label, 'decided_by': 'HUMAN_BROWSER_CHANNEL', 'attestation': ATTESTATION, 'requested_by': r['requested_by'],
             'decided_utc': time.time(), 'result': result,
             **({'preserve': (body.get('preserve') or '').strip()} if ans == 'REQUEST_CHANGES' and (body.get('preserve') or '').strip() else {}),
             **({'change': (body.get('change') or '').strip()} if ans == 'REQUEST_CHANGES' and (body.get('change') or '').strip() else {}),
             **({'revision_scope': rs_saved} if rs_saved is not None else {}),
             **({'via': via} if via else {})}
        try: ap.atomic(self.w.within(self.dir(rid) / 'OUTCOME.json', 'decision outcome'), ws.canonical(json.loads(json.dumps(o, default=str))))
        except (OSError, ValueError) as ex:
            if ans == 'DECLINE': raise ap.NotRecorded('DECISION_NOT_RECORDED: your answer was not recorded and nothing was decided. ' + problems.explain(ex)) from None
            return dict(self.show(rid), result=json.loads(json.dumps(result, default=str)), decision_state='RECORDED', answer_record='NOT_WRITTEN', answer_note='Your decision is recorded. Only the answer of this request could not be filed. ' + problems.explain(ex))
        _fire_commit('DECISION', rid, ans_label, o['decided_utc'])
        return self.show(rid)

    def withdraw(self, rid, actor, reason=None, superseded_by=None):
        """Withdraw an unanswered Inbox request (issue #82). Never approves, rejects, or launches anything."""
        s = self.show(rid); r = s['request']
        need(s['outcome'] is None, 'DECISION_ALREADY_ANSWERED: an answered request stays in history and cannot be withdrawn')
        need(s['state'] in ('OPEN', 'STALE'), 'DECISION_IS_' + s['state'])
        human_actors = {'HUMAN', 'HUMAN_UI', 'HUMAN_BROWSER_CHANNEL'}
        if actor not in human_actors:
            need(r.get('requested_by') not in human_actors, 'WITHDRAW_ONLY_OWN_REQUEST: an agent may withdraw only its own unanswered requests')
        need(reason is None or (isinstance(reason, str) and len(reason) <= 200 and reason.isprintable()), 'REASON_INVALID: one line, up to 200 characters')
        if superseded_by is not None:
            need(isinstance(superseded_by, str) and superseded_by != rid and (ID.match(superseded_by) is not None or wo_mod.WO_ID.match(superseded_by) is not None), 'SUPERSEDED_BY_INVALID: give another request id or work order id')
            if ID.match(superseded_by): self.dir(superseded_by)
            else: wo_mod.Orders(self.w).order(superseded_by)
        o = {'schema': 'SANDWICH_DECISION_OUTCOME/v1', 'request_sha256': r['request_sha256'], 'answer': 'WITHDRAWN', 'decided_by': actor,
             'requested_by': r['requested_by'], 'withdrawn_utc': time.time(), 'reason': (reason or 'Withdrawn by requester'),
             **({'superseded_by': superseded_by} if superseded_by else {}), 'result': None}
        ap.atomic(self.w.within(self.dir(rid) / 'OUTCOME.json', 'decision outcome'), ws.canonical(o))
        return self.show(rid)

    # ---- several answers with one HUMAN confirmation (an exact selection the HUMAN saw) ----
    def on_its_own(self, s):
        """Why this request cannot be confirmed in a batch, or None."""
        r = s['request']
        if s['state'] != 'OPEN': return f"It is {s['state'].lower()} now."
        if r['kind'] in ON_ITS_OWN: return ON_ITS_OWN[r['kind']]
        if r['kind'] == 'PAGE_SELECT':
            from . import review
            try:
                if review.split(review.advisory(self.A.version(r['facts']['page'], r['facts']['version_id'])[0]['checks'])['warnings'])[0]: return 'This page has findings that you accept or not: look at it and answer it on its own.'
            except (OSError, ValueError, KeyError, TypeError): return 'Its review version cannot be read now.'
        return None

    def selection(self, body, now=True):
        """Check an exact selection before the HUMAN is asked: every item open as shown, none needing its own answer, none
        depending on another. Refused as a whole otherwise; nothing is asked and nothing is decided. With now=False (after
        the window) only what the HUMAN confirmed is checked: each item's state is checked again when it is answered."""
        items, ans = body.get('items'), body.get('answer')
        need(ans in ('CONFIRM', 'DECLINE'), 'DECISION_ANSWER_INVALID'); need(isinstance(items, list) and 1 <= len(items) <= MAX_BATCH and all(isinstance(i, dict) for i in items), f'BATCH_SELECTION_INVALID: 1 to {MAX_BATCH} requests')
        need(len({i.get('id') for i in items}) == len(items), 'BATCH_SELECTION_INVALID: a request is listed twice')
        out, about = [], {}
        for i in items:
            r = self.request(i.get('id')) if not now else None
            if now: s = self.show(i.get('id')); r = s['request']
            need(i.get('request_sha256') == r['request_sha256'], 'DECISION_RELOAD')
            if ans == 'CONFIRM':
                need(seen(r, i), f"LOOK_AT_IT_FIRST: {r['id']}"); k = subject(r); need(k not in about, f"BATCH_ITEMS_DEPEND_ON_EACH_OTHER: {about.get(k)} and {r['id']} are about the same thing; answer one first"); about[k] = r['id']
                if now: why = self.on_its_own(s); need(why is None, f"BATCH_ITEM_ON_ITS_OWN: {r['id']}: {why}")
                else: need(r['kind'] not in ON_ITS_OWN, f"BATCH_ITEM_ON_ITS_OWN: {r['id']}")
            elif now: need(s['state'] in ('OPEN', 'STALE'), f"DECISION_IS_{s['state']}: {r['id']}")
            out.append(r)
        return out

    def batch_ids(self):
        b = self.w.root / 'reviews' / 'decision-batches'
        return sorted(p.name for p in b.iterdir() if BATCH_ID.match(p.name)) if b.is_dir() else []

    def batch(self, body, asked, unlock=None, lock=contextlib.nullcontext):
        """After the HUMAN confirmed the selection in one window: each item answered on its own, checked again now.
        CONFIRMED / DECLINED, SKIPPED (it changed since it was shown: nothing decided), REFUSED (its own check refused it:
        nothing decided), or UNKNOWN (it cannot be said now whether it took effect: look at it)."""
        with lock():
            reqs = self.selection(body, now=False); bid = f'DB-{len(self.batch_ids()) + 1:04d}-{secrets.token_hex(4).upper()}'
            d = self.w.within(self.w.root / 'reviews' / 'decision-batches' / bid, 'decision batch'); ans = body['answer']
            sel = {'schema': BATCH_SCHEMA, 'id': bid, 'project_id': self.w.config['project_id'], 'answer': ans, 'decided_by': 'HUMAN_BROWSER_CHANNEL', 'attestation': ATTESTATION,
                   'window_sha256': hashlib.sha256(asked.encode('utf-8')).hexdigest(), 'items': [{'id': r['id'], 'request_sha256': r['request_sha256'], 'kind': r['kind'], 'question': r['question']} for r in reqs], 'created_utc': time.time()}
            sel['selection_sha256'] = ws.digest(sel)
            try: ap.atomic(d / 'SELECTION.json', ws.canonical(sel))
            except OSError as ex: raise ap.NotRecorded('DECISION_NOT_RECORDED: nothing was decided. ' + problems.explain(ex)) from None
        results = []
        for i, r in zip(body['items'], reqs):
            b = {'id': r['id'], 'request_sha256': r['request_sha256'], 'answer': ans, 'looked': i.get('looked') is True, 'shown': i.get('shown') is True}
            try:
                with lock(): s = self.answer(b, unlock, via={'batch': bid})
                done = s['state'] in ('CONFIRMED', 'DECLINED') and not s.get('answer_note')  # otherwise decided, but its answer could not be filed
                results.append({'id': r['id'], 'outcome': s['state'] if done else 'RECORDED', **({} if done else {'note': s.get('answer_note') or 'The decision is recorded; only the answer of this request could not be filed.'})})
            except Exception as ex:
                c = said(ex).split(':')[0]; st = getattr(ex, 'decision_state', 'NOT_RECORDED' if isinstance(ex, ValueError) else 'UNKNOWN')
                try:
                    with lock():
                        if self.show(r['id'])['state'] == 'INTERRUPTED': st = 'UNKNOWN'  # its step may have taken effect: look at it
                except Exception: st = 'UNKNOWN'
                results.append({'id': r['id'], 'outcome': 'UNKNOWN' if st == 'UNKNOWN' else 'RECORDED' if st == 'RECORDED' else 'SKIPPED' if c.startswith('DECISION_IS_') or c == 'DECISION_RELOAD' else 'REFUSED', 'reason': said(ex)[:300]})
        out = {'schema': BATCH_SCHEMA, 'id': bid, 'selection_sha256': sel['selection_sha256'], 'results': results, 'finished_utc': time.time()}
        try:
            with lock(): ap.atomic(d / 'OUTCOMES.json', ws.canonical(out))
            _fire_commit('BATCH', bid, ans, out['finished_utc'])
        except OSError as ex: out['note'] = 'Every answer is recorded with its request; only the summary of this batch could not be filed. ' + problems.explain(ex)
        return out

    def batches(self):
        out = []
        for bid in self.batch_ids():
            d = self.w.root / 'reviews' / 'decision-batches' / bid
            try:
                s = ws.read_json(d / 'SELECTION.json'); need(ws.digest({k: v for k, v in s.items() if k != 'selection_sha256'}) == s['selection_sha256'], 'DECISION_BATCH_CORRUPT')
                o = ws.read_json(d / 'OUTCOMES.json') if (d / 'OUTCOMES.json').is_file() else None
                out.append({'id': bid, 'answer': s['answer'], 'at': s['created_utc'], 'finished': o and o.get('finished_utc'), 'items': s['items'], 'results': o and o['results'], 'complete': bool(o and o.get('selection_sha256') == s['selection_sha256'])})
            except (OSError, ValueError, KeyError, TypeError) as ex: out.append({'id': bid, 'problem': said(ex)[:200]})
        return out

    # ---- a decision the HUMAN makes directly (no request first): shown, asked once, then filed and answered together ----
    def direct(self, kind, args, shown_facts, unlock=None):
        need(kind in DIRECT, 'DIRECT_DECISION_NOT_AVAILABLE: ' + kind); need(self.facts(kind, args) == shown_facts, 'DECISION_CHANGED_WHILE_ASKED: nothing was decided; look again')
        s = self.create(kind, args, 'HUMAN', direct=True); r = s['request']; need(r['facts'] == shown_facts, 'DECISION_CHANGED_WHILE_ASKED: nothing was decided; look again')
        return self.answer({'id': r['id'], 'request_sha256': r['request_sha256'], 'answer': 'CONFIRM', 'looked': True}, unlock, via={'direct': True})

    # ---- approve selected pages from Pages (issue #62): the exact versions the HUMAN saw, one window, each recorded on its own ----
    def pages_shown(self, items):
        """Before the window: the facts of each selected page version, exactly as approving it would check them. Refused as a
        whole when a page cannot be approved together (it changed, has findings to accept, or a technical problem)."""
        need(isinstance(items, list) and 1 <= len(items) <= MAX_BATCH and all(isinstance(i, dict) for i in items), f'PAGE_SELECTION_INVALID: 1 to {MAX_BATCH} pages')
        need(len({i.get('page') for i in items}) == len(items), 'PAGE_SELECTION_INVALID: a page is listed twice'); out = []
        from . import review
        for i in items:
            need(i.get('shown') is True, f"LOOK_AT_IT_FIRST: {i.get('page')}"); args = {'page': str(i.get('page')), 'version_id': str(i.get('version_id'))}
            f = self.facts('PAGE_SELECT', args)
            need(not review.split(review.advisory(self.A.version(args['page'], args['version_id'])[0]['checks'])['warnings'])[0], f"PAGE_ON_ITS_OWN: {args['page']}: it has findings that you accept or not; review it on its own")
            out.append((args, f))
        return out

    def pages_approve(self, shown, asked, unlock=None, lock=contextlib.nullcontext):
        """After the HUMAN confirmed the shown pages: a request per page that is still exactly as shown (filed as the HUMAN's
        own), then answered on its own like any batch; a page that changed meanwhile is SKIPPED with no request."""
        skipped, items, pages = [], [], {}
        with lock():
            for args, f in shown:
                try: now = self.facts('PAGE_SELECT', args)
                except Exception as ex: skipped.append({'id': None, 'page': args['page'], 'outcome': 'SKIPPED', 'reason': said(ex)[:300]}); continue
                if now != f: skipped.append({'id': None, 'page': args['page'], 'outcome': 'SKIPPED', 'reason': 'The page changed after you looked at it. Nothing was decided for it.'}); continue
                r = self.create('PAGE_SELECT', args, 'HUMAN', direct=True)['request']; items.append({'id': r['id'], 'request_sha256': r['request_sha256'], 'shown': True}); pages[r['id']] = args['page']
        out = self.batch({'answer': 'CONFIRM', 'items': items}, asked, unlock, lock) if items else {'id': None, 'results': []}
        return dict(out, results=[dict(x, page=pages.get(x['id'])) for x in out['results']] + skipped)

    def took_effect(self, k, f):
        """After an error: may the story or the work order have moved all the same? (Pages say it themselves.)"""
        try:
            if k == 'STORY_APPOINT': c = story_mod.Store(self.w.root).current(); return (c and c['version_id']) != f['base_version']
            if k == 'DOCUMENT_APPOINT':
                from . import documents as doc_mod
                c = doc_mod.Store(self.w.root).current(f['document']); return (c and c['version_id']) != f['base_current']
            if k == 'PAGE_NUMBERING':
                from . import numbering
                e = numbering.current(self.w); return (e and e['epoch_sha256']) != f['base_epoch']
            if k == 'REFERENCE_RULING':
                from . import library
                return library.file_base(self.w, f['entity'], f['sha256'], f['role']) != f['base_ruling']
            if k.startswith('WORK_ORDER_'): return wo_mod.Orders(self.w).show(f['id'])['state'] in {'WORK_ORDER_AUTHORIZE': ('AUTHORIZED', 'EXECUTING'), 'WORK_ORDER_ACCEPT': ('ACCEPTED', 'CHANGES_REQUESTED'), 'WORK_ORDER_REJECT': ('REJECTED',)}[k]
        except (OSError, ValueError, KeyError, TypeError): return True
        return False

    def _carry_out(self, k, f, body, unlock, rid):
        result = None
        if k == 'PAGE_SELECT': result = self.A.apply(f['page'], {'version_id': f['version_id'], 'approval_revision': f['approval_revision'], 'approval_base_hash': f['approval_hash'], 'confirmation': ap.APPROVE_PHRASE, 'acknowledge_visual_findings': body.get('acknowledge_findings') is True, 'shown': body.get('shown') is True}, 'APPROVE', 'HUMAN_UI')
        elif k == 'PAGE_WITHDRAW': result = self.A.apply(f['page'], {'version_id': f['version_id'], 'approval_revision': f['approval_revision'], 'approval_base_hash': f['approval_hash'], 'confirmation': ap.WITHDRAW_PHRASE}, 'WITHDRAW', 'HUMAN_UI')
        elif k == 'PAGE_FINAL': result = self.A.appoint_final(f['page'], {'version_id': f['version_id'], 'approval_event': f['approval_hash'], 'final_revision': f['final_revision'], 'final_base_hash': f['final_hash'], 'confirmation': ap.FINAL_PHRASE,
                                                              **{x: body.get(x) for x in ('approver', 'layout_reference', 'final_qa_reference')}}, 'HUMAN_UI')
        elif k == 'STORY_APPOINT': result = story_mod.Store(self.w.root).confirm(f['proposal_id'], f['base_version'], True, 'HUMAN_LOCAL_BROWSER_SESSION')
        elif k == 'LETTERING_UNLOCK': need(unlock is not None, 'UNLOCK_NOT_AVAILABLE'); result = unlock(f, rid)
        elif k == 'DIALOGUE_REVISION':
            from . import dialogue_revisions as dr_mod
            if unlock is not None and hasattr(unlock, 'require_no_editor'): unlock.require_no_editor()
            result = dr_mod.apply_proposal(self.w, f['page'], f['proposal_id'], f['proposal_sha256'], request_id=rid)
        elif k == 'PAGE_NUMBERING':
            from . import numbering
            result = numbering.confirm(self.w, f, rid, 'HUMAN_LOCAL_BROWSER_SESSION')
        elif k == 'REFERENCE_RULING':
            from . import library
            result = library.record(self.w, f, rid, 'HUMAN_LOCAL_BROWSER_SESSION')
        elif k == 'DOCUMENT_APPOINT':
            from . import documents as doc_mod
            result = doc_mod.Store(self.w.root).appoint(f['document'], f['version_id'], f['base_current'], 'HUMAN_LOCAL_BROWSER_SESSION', rid)
        else:
            O = wo_mod.Orders(self.w); b = {'id': f['id'], 'order_sha256': f['order_sha256']}
            if k == 'WORK_ORDER_AUTHORIZE':
                if f['state'] == 'PREPARED': O.human({**b, 'operation': 'REVIEW'})
                result = O.human({**b, 'operation': 'AUTHORIZE', 'confirmation': wo_mod.AUTHORIZE_PHRASE})['event']
            elif k == 'WORK_ORDER_ACCEPT': result = O.human({**b, 'operation': 'ACCEPT', 'confirmation': wo_mod.ACCEPT_PHRASE})['event']
            else: result = O.human({**b, 'operation': 'REJECT', 'reason': str(body.get('reason') or '')[:500]})['event']
        return result
