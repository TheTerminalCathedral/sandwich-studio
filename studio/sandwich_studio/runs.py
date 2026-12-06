"""Production runs and attempts (WP06, P0; docs/RUNS.md): an append-only archive per page.

    sources/runs/<PAGE>/<RUN_ID>/RUN.json                       written once
    sources/runs/<PAGE>/<RUN_ID>/attempts/<NNNN>/ATTEMPT.json   written once; names the previous attempt by hash
    sources/runs/<PAGE>/<RUN_ID>/attempts/<NNNN>/files/...      the attempt's files, byte for byte

An attempt holds what a try at a page produced and what was said about it, each file with its role: ART, RECEIPT,
WORK_ORDER, QA, REVIEW, HUMAN_APPROVAL (a HUMAN approval document of the past) or OTHER.

- Nothing is ever overwritten or removed. A new attempt is added beside the old ones, numbered on; each names the
  previous attempt's hash, so a change, a gap or an attempt put in later is found when the run is read.
- A Studio attempt is archived from a work order of the page (the order, its journal, its result receipt and its result
  files, checked again against the hashes recorded at submission). An agent never adds a HUMAN approval document.
- An imported run (SANDWICH_RUN_PACKAGE/v1, with the package rules of the import contract) is read-only history: its
  files keep their bytes and hashes, and no attempt is ever added to it. A HUMAN approval document in it is evidence of
  the past, not a Studio decision.
- Archiving changes no page, decides nothing and approves nothing."""
import json, re, time
from pathlib import Path
from sandwich_lettering import safe_files
from sandwich_lettering.english import said
from . import import_contract as ic, workspace as ws, work_orders as wo

RUN_SCHEMA, ATTEMPT_SCHEMA = 'SANDWICH_RUN/v1', 'SANDWICH_RUN_ATTEMPT/v1'
PACKAGE_SCHEMA, MANIFEST = 'SANDWICH_RUN_PACKAGE/v1', 'RUN_PACKAGE.json'
ROLES = ('ART', 'RECEIPT', 'WORK_ORDER', 'QA', 'REVIEW', 'HUMAN_APPROVAL', 'OTHER')
RUN_ID = re.compile(r'^RUN_[0-9A-F]{16}$')
FILE = re.compile(r'^[A-Za-z0-9][A-Za-z0-9._-]{0,99}(/[A-Za-z0-9][A-Za-z0-9._-]{0,99}){0,4}$')
need = ic.need


def _bytes(v): return (json.dumps(v, indent=1, sort_keys=True, ensure_ascii=False) + '\n').encode('utf-8')


def now(): return time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())


class Runs:
    def __init__(self, w):
        self.w = w; self.base = w.root / 'sources' / 'runs'

    def page(self, page):
        self.w.page_dir(page)  # the page exists
        d = self.base / page
        for q in (self.base, d): need(not safe_files.is_link(q), 'RUN_AREA_LINK_REFUSED')
        return d

    def dir(self, page, rid):
        need(isinstance(rid, str) and RUN_ID.match(rid) is not None, 'RUN_ID_INVALID'); d = self.page(page) / rid
        need(d.is_dir() and not safe_files.is_link(d), 'RUN_NOT_FOUND: ' + rid); return d

    # ---- read: everything verified on every read -----------------------------------------------------------------
    def run(self, page, rid):
        d = self.dir(page, rid); r = ws.read_json(d / 'RUN.json')
        need(r.get('schema') == RUN_SCHEMA and r.get('run_id') == rid and r.get('page') == page, 'RUN_CHANGED: ' + rid)
        need(ic.sha(_bytes({k: v for k, v in r.items() if k != 'run_id'}))[:16] == rid[4:], 'RUN_CHANGED: ' + rid)
        return r

    def attempts(self, page, rid):
        """Every attempt, checked: contiguous numbers, each names the previous one's hash, every file has its bytes, and
        each fits the run's origin (a Studio attempt is made by an agent and holds no HUMAN approval document; an imported
        run holds only imported attempts)."""
        origin = self.run(page, rid)['origin']; d = self.dir(page, rid) / 'attempts'; out, prev, problems = [], None, []
        names = sorted(p.name for p in d.iterdir() if not p.name.startswith('.')) if d.is_dir() else []
        for n, name in enumerate(names, 1):
            if name != f'{n:04d}': problems.append(f'ATTEMPT_SEQUENCE_BROKEN: {name}'); break
            p = d / name; data = (p / 'ATTEMPT.json').read_bytes(); a = json.loads(data)
            if a.get('schema') != ATTEMPT_SCHEMA or a.get('n') != n or a.get('run_id') != rid or a.get('previous') != prev: problems.append(f'ATTEMPT_CHAIN_BROKEN: {name}')
            if (origin == 'IMPORTED') != (a.get('actor') == 'IMPORT') or (origin != 'IMPORTED' and (a.get('actor') == 'HUMAN' or any(f.get('role') == 'HUMAN_APPROVAL' for f in a.get('files', [])))):
                problems.append(f'ATTEMPT_DOES_NOT_FIT_ITS_RUN: {name}')
            for f in a.get('files', []):
                if not (isinstance(f.get('file'), str) and FILE.match(f['file'])): problems.append(f'ATTEMPT_FILE_NAME_INVALID: {name}'); continue
                q = p / 'files' / f['file']
                if safe_files.is_link(q) or not q.is_file() or ic.sha(q.read_bytes()) != f['sha256']: problems.append(f"ATTEMPT_FILE_CHANGED: {name}/{f['file']}")
            prev = ic.sha(data); out.append(dict(a, attempt_sha256=prev))
        return out, problems

    def show(self, page, rid):
        r = self.run(page, rid); a, problems = self.attempts(page, rid)
        return {'run': r, 'attempts': a, 'problems': problems, 'read_only': r['origin'] == 'IMPORTED',
                'note': 'History of tries at this page. Nothing here is a Studio decision; an imported HUMAN approval document is evidence of the past.'}

    def list(self, page):
        d = self.page(page); out = []
        for p in (sorted(q for q in d.iterdir() if not q.name.startswith('.')) if d.is_dir() else []):
            try: s = self.show(page, p.name); out.append({'run_id': p.name, 'label': s['run']['label'], 'origin': s['run']['origin'], 'attempts': len(s['attempts']), 'problems': s['problems']})
            except (ValueError, OSError, KeyError, TypeError) as ex: out.append({'run_id': p.name, 'problems': [said(ex)[:200]]})  # one damaged run never hides the others
        return {'page': page, 'runs': out}

    def art_file(self, page, rid, n, name):
        """One ART image of an attempt, for viewing, only while its run reads without a problem."""
        att, problems = self.attempts(page, rid); need(not problems, 'RUN_DAMAGED: ' + '; '.join(problems)[:200])
        a = next((x for x in att if str(x['n']) == str(n).lstrip('0')), None); f = a and next((x for x in a['files'] if x['file'] == name and x['role'] == 'ART'), None)
        need(f is not None and name.lower().endswith(('.png', '.jpg', '.jpeg')), 'RUN_FILE_NOT_FOUND: an ART image of the attempt')
        return self.w.within(self.dir(page, rid) / 'attempts' / f"{a['n']:04d}" / 'files' / name, 'run file')

    # ---- write: once, never in place ------------------------------------------------------------------------------
    def create(self, page, label, purpose='', origin='STUDIO', imported=None):
        ic.text(label, 'label', 120); ic.text(purpose, 'purpose', 2000, empty=True)
        r = {'schema': RUN_SCHEMA, 'page': page, 'label': label, 'purpose': purpose, 'origin': origin, 'created_utc': now(), **({'import': imported} if imported else {})}
        rid = 'RUN_' + ic.sha(_bytes(r))[:16]; d = self.page(page) / rid; need(not d.exists(), 'RUN_EXISTS: ' + rid)
        work = self.page(page) / f'.incoming-{rid}'; safe_files.put(work / 'RUN.json', _bytes(dict(r, run_id=rid))); safe_files.move(work, d)
        return dict(r, run_id=rid)

    def _attempt(self, page, rid, files, actor, extra):
        """files: [(role, name, bytes, extra)]. Adds attempt n+1 beside the others."""
        r = self.run(page, rid); att, problems = self.attempts(page, rid); need(not problems, 'RUN_DAMAGED: ' + '; '.join(problems)[:300])
        need(files and len(files) <= 500, 'ATTEMPT_FILES_INVALID'); seen = set(); listed = []
        for role, name, data, more in files:
            need(role in ROLES, 'ATTEMPT_ROLE_INVALID: ' + ', '.join(ROLES)); need(isinstance(name, str) and FILE.match(name) is not None and name not in seen, 'ATTEMPT_FILE_NAME_INVALID: ' + str(name)[:80]); seen.add(name)
            listed.append({'role': role, 'file': name, 'sha256': ic.sha(data), 'bytes': len(data), **more})
        n = len(att) + 1; prev = att[-1]['attempt_sha256'] if att else None
        a = {'schema': ATTEMPT_SCHEMA, 'run_id': rid, 'page': page, 'n': n, 'previous': prev, 'actor': actor, 'created_utc': now(), 'files': listed, **extra}
        d = self.dir(page, rid) / 'attempts'; dest = d / f'{n:04d}'; need(not dest.exists(), 'ATTEMPT_EXISTS'); work = d / f'.incoming-{n:04d}'
        if work.exists(): safe_files.move(work, d / f'.interrupted-{n:04d}-{time.time_ns()}')  # left by a write that never finished: kept aside, never part of an attempt
        for (_, name, data, _) in files: safe_files.put(work / 'files' / name, data)
        safe_files.put(work / 'ATTEMPT.json', _bytes(a)); safe_files.move(work, dest)
        return {'run_id': rid, 'attempt': n, 'files': len(listed), 'note': 'Added beside the earlier attempts. No page changed; nothing was decided.'}

    def add_from_work_order(self, page, rid, wid, note=None, actor='AGENT'):
        """A Studio attempt from a work order of this page: the order, its journal, its result receipt and its result files."""
        r = self.run(page, rid); need(r['origin'] != 'IMPORTED', 'RUN_IS_IMPORTED_HISTORY: an imported run is read-only; start a new run')
        st = wo.Orders(self.w); o = st.order(wid); need(o['scope'].get('page') == page, 'WORK_ORDER_IS_FOR_ANOTHER_PAGE')
        need(all((a.get('work_order') or {}).get('id') != wid for a in self.attempts(page, rid)[0]), 'WORK_ORDER_ALREADY_IN_THIS_RUN')
        state = st.state(wid); need(state in ('RESULT_READY', 'VALIDATED', 'ACCEPTED', 'REJECTED'), 'WORK_ORDER_HAS_NO_RESULT_YET: archive a try once its result is submitted (or it was rejected)')
        files = [('WORK_ORDER', 'work-order/WORK_ORDER.json', (st.rec(wid) / 'WORK_ORDER.json').read_bytes(), {})]
        files += [('RECEIPT', 'work-order/events/' + p.name, p.read_bytes(), {}) for p in sorted((st.rec(wid) / 'events').glob('*.json'))]  # the journal's own files, byte for byte
        st.events(wid)  # and they still form their chain
        if (st.rec(wid) / 'RESULT.json').is_file():
            need(not st.result_drift(wid), 'RESULT_FILES_CHANGED_AFTER_SUBMISSION'); res = json.loads((st.rec(wid) / 'RESULT.json').read_bytes())
            files.append(('RECEIPT', 'work-order/RESULT.json', (st.rec(wid) / 'RESULT.json').read_bytes(), {}))
            for rel, h in sorted(res['files'].items()):
                data = st.result_file(wid, rel).read_bytes(); need(ic.sha(data) == h, 'RESULT_FILES_CHANGED_AFTER_SUBMISSION')
                role = 'ART' if rel.lower().endswith(('.png', '.jpg', '.jpeg')) else 'REVIEW' if o['operation'] == 'PAGE_LETTERING_REVIEW_NOTES' else 'RECEIPT' if o['operation'] in wo.PRODUCTION else 'OTHER'  # a repair's REPAIR.md says what was done
                files.append((role, 'result/' + rel, data, {}))
        if note is not None: ic.text(note, 'note', 4000)
        return self._attempt(page, rid, files, actor, {'work_order': {'id': wid, 'operation': o['operation'], 'state': state}, **({'note': note} if note else {})})

    # ---- import of existing runs (read-only history) -----------------------------------------------------------
    def validate(self, folder):
        try: return self._validate(folder)
        except (TypeError, AttributeError, KeyError, IndexError, RecursionError): raise ic.ImportContractError('RUN_PACKAGE_INVALID: a value in the package has the wrong form (see docs/RUNS.md)') from None

    def _validate(self, folder):
        pkg = ic.Package(folder, MANIFEST); m = pkg.manifest; ic.keys(m, ('schema', 'source', 'page', 'runs')); need(m['schema'] == PACKAGE_SCHEMA, 'RUN_PACKAGE_SCHEMA_UNSUPPORTED')
        src = ic.keys(m['source'], ('label', 'tool'), what='source'); ic.text(src['label'], 'source.label', 120); ic.text(src['tool'], 'source.tool', 120)
        need(not any(x in src['label'] + src['tool'] for x in ('/', '\\', ':')), 'IMPORT_SOURCE_LABEL_IS_A_PATH: name the source, not where it is')
        self.w.page_dir(m['page']); need(isinstance(m['runs'], list) and 0 < len(m['runs']) <= 500, 'RUN_PACKAGE_INVALID: runs')
        import_id = 'RUNS_' + ic.sha(pkg.manifest_bytes)[:24]; runs, labels = [], set()
        for i, r in enumerate(m['runs']):
            what = f'runs[{i}]'; ic.keys(r, ('label', 'attempts'), ('purpose', 'created_utc', 'recorded_path'), what); ic.text(r['label'], what + '.label', 120); need(r['label'] not in labels, 'RUN_LABEL_DUPLICATE: ' + r['label']); labels.add(r['label'])
            for k in ('purpose', 'created_utc'):
                if k in r: ic.text(r[k], f'{what}.{k}', 2000)
            if 'recorded_path' in r: ic.relative_record_path(r['recorded_path'], what + '.recorded_path')
            need(isinstance(r['attempts'], list) and 0 < len(r['attempts']) <= 500, f'RUN_PACKAGE_INVALID: {what}.attempts'); atts = []
            for k, a in enumerate(r['attempts']):
                aw = f'{what}.attempts[{k}]'; ic.keys(a, ('files',), ('label', 'created_utc', 'note'), aw)
                for x in ('label', 'created_utc', 'note'):
                    if x in a: ic.text(a[x], f'{aw}.{x}', 4000)
                need(isinstance(a['files'], list) and 0 < len(a['files']) <= 500, f'RUN_PACKAGE_INVALID: {aw}.files'); fs = []
                for j, f in enumerate(a['files']):
                    fw = f'{aw}.files[{j}]'; ic.keys(f, ('file', 'sha256', 'role'), ('name', 'recorded_path'), fw); need(f['role'] in ROLES, f'ATTEMPT_ROLE_INVALID: {fw}')
                    data = pkg.bound({'file': f['file'], 'sha256': f['sha256']}, fw); name = f.get('name') or Path(f['file']).name
                    need(isinstance(name, str) and FILE.match(name) is not None and name not in {x[1] for x in fs}, f'ATTEMPT_FILE_NAME_INVALID: {fw} (letters, digits, . _ -, unique in the attempt)')
                    if 'recorded_path' in f: ic.relative_record_path(f['recorded_path'], fw + '.recorded_path')
                    fs.append((f['role'], name, data, {k: f[k] for k in ('recorded_path',) if k in f}))
                atts.append({'files': fs, 'extra': {k: a[k] for k in ('label', 'created_utc', 'note') if k in a}})
            runs.append({'label': r['label'], 'purpose': r.get('purpose', ''), 'imported': {'import_id': import_id, 'source': src, **{k: r[k] for k in ('created_utc', 'recorded_path') if k in r}}, 'attempts': atts})
        return {'page': m['page'], 'import_id': import_id, 'runs': runs}

    def report(self, plan):
        return {'valid': True, 'import_id': plan['import_id'], 'page': plan['page'], 'runs': [{'label': r['label'], 'attempts': len(r['attempts']), 'files': sum(len(a['files']) for a in r['attempts'])} for r in plan['runs']],
                'note': 'Valid is not approved. Imported runs are read-only history; a HUMAN approval document in them is evidence of the past.'}

    def import_runs(self, folder, by='AGENT'):
        """`by` is who imported it (the agent, or the command line); a HUMAN approval document in the package is what the
        package says, recorded as imported evidence, never as a Studio decision."""
        plan = self.validate(folder); page = plan['page']; out = []
        have = {}
        for x in self.list(page)['runs']:
            if x.get('origin') == 'IMPORTED': have[(self.run(page, x['run_id'])['import']['import_id'], x['label'])] = x
        for r in plan['runs']:
            old = have.get((plan['import_id'], r['label']))
            if old:
                need(old['attempts'] == len(r['attempts']) and not old['problems'], f"RUN_IMPORT_INCOMPLETE: {old['run_id']} holds {old['attempts']} of {len(r['attempts'])} attempts; it stays as it is (nothing is removed); tell the HUMAN")
                out.append({'label': r['label'], 'skipped': 'already imported'}); continue
            run = self.create(page, r['label'], r['purpose'], 'IMPORTED', dict(r['imported'], imported_by=by))
            for a in r['attempts']: self._attempt(page, run['run_id'], a['files'], 'IMPORT', a['extra'])
            out.append({'label': r['label'], 'run_id': run['run_id'], 'attempts': len(r['attempts'])})
        return {'import_id': plan['import_id'], 'page': page, 'runs': out, 'note': 'Files kept byte for byte. Read-only history; nothing was decided.'}


def run(a):
    """The command line: runs list | show | import-check | import."""
    from . import authoring
    if a.sub == 'import':
        w = authoring.open_project(a.project); return Runs(w).import_runs(a.package, by='COMMAND_LINE')
    w = ws.Workspace(a.project); r = Runs(w)
    if a.sub == 'import-check': return r.report(r.validate(a.package))
    if a.sub == 'show': return r.show(a.page, a.run)
    return r.list(a.page)
