"""Masters with roles (WP04, P0 part): several files per character, each with a role, a status and where that status
came from, kept in the project's existing masters catalog (sources/masters/MASTERS.json, SANDWICH_MASTERS/v0.1).

The catalog is extended, never replaced. A character's file entry may now say:

    {"path": "assets/masters/<SHA>.png", "sha256": "<SHA>",
     "role": "IDENTITY" | "DESIGN" | "GENERATION" | "LOOK" | "CANDIDATE" | ...,   what the file is for
     "label": "...",                                                              a name for it
     "status": "CANDIDATE" | "SELECTED" | "APPROVED",                             how far it got
     "authority": {"by": "IMPORTED_LABEL", "label_source": "...", "decision_ref": "..."}}  where SELECTED/APPROVED came from

Rules:
- Entries are only ever added, never changed or removed (an upgrade checks this). A file with a second role gets a
  second entry; one file named by two characters (a shared design) is stored once.
- Several files of one character may be current together, one per role, and nothing chooses one of them silently:
  every view and every task shows all of them with their roles.
- The Studio never approves a master by itself, and an agent never adds a file as SELECTED or APPROVED. Those statuses
  come only from an import, as imported labels with the decision they rest on as text; they are not Studio decisions."""
import json, re
from pathlib import Path
from . import authoring, import_contract as ic, workspace as ws

PACKAGE_SCHEMA = 'SANDWICH_MASTER_PACKAGE/v1'
MANIFEST = 'MASTER_PACKAGE.json'
ROLE = re.compile(r'^[A-Z][A-Z0-9_]{1,31}$')
STATUSES = ('CANDIDATE', 'SELECTED', 'APPROVED')
MAX_IMAGE = 20 * 1024 * 1024
need = ic.need


def entry(path, sha256, role=None, label=None, status=None, authority=None):
    """A catalog entry. Without a role it is the plain entry the catalog always had."""
    e = {'path': path, 'sha256': sha256}
    if role is None:
        need(label is None and status is None and authority is None, 'MASTER_ROLE_REQUIRED: give the role of the file')
        return e
    need(isinstance(role, str) and ROLE.match(role) is not None, 'MASTER_ROLE_INVALID: capitals, digits and _, for example IDENTITY or DESIGN')
    status = status or 'CANDIDATE'; need(status in STATUSES, 'MASTER_STATUS_INVALID: ' + ', '.join(STATUSES))
    if label is not None: ic.text(label, 'label', 120)
    need((status == 'CANDIDATE') == (authority is None), 'MASTER_STATUS_NEEDS_ITS_SOURCE: SELECTED or APPROVED comes only from an import, as an imported label with its source')
    e.update(role=role, status=status, **({'label': label} if label is not None else {}))
    if authority is not None:
        a = ic.keys(authority, ('label_source',), ('decision_ref',), 'authority'); ic.text(a['label_source'], 'authority.label_source', 300)
        if 'decision_ref' in a: ic.text(a['decision_ref'], 'authority.decision_ref', 300)
        e['authority'] = dict(a, by='IMPORTED_LABEL')
    return e


def add(m, cid, e):
    """Append an entry to a character (never changes one); an entry that is already there is not added twice, even when a
    later import of the same registry (another import_id) says it again."""
    if _same(e) not in [_same(x) for x in m['masters'][cid]['assets']]: m['masters'][cid]['assets'].append(e); return True
    return False


def _same(e):
    e = {k: v for k, v in e.items() if k != 'origin'}; a = e.get('authority')  # where a file came from does not make it another entry
    return dict(e, authority={k: v for k, v in a.items() if k not in ('import_id', 'package_source')}) if isinstance(a, dict) else e


# ---- import of an existing registry (a package; image bytes kept) --------------------------------------------------
def validate(folder):
    try: return _validate(folder)
    except (TypeError, AttributeError, KeyError, IndexError, RecursionError):
        raise ic.ImportContractError('MASTER_PACKAGE_INVALID: a value in the package has the wrong form (see docs/MASTERS.md)') from None


def _validate(folder):
    pkg = ic.Package(folder, MANIFEST); m = pkg.manifest
    ic.keys(m, ('schema', 'source', 'characters')); need(m['schema'] == PACKAGE_SCHEMA, 'MASTER_PACKAGE_SCHEMA_UNSUPPORTED')
    src = ic.keys(m['source'], ('label', 'tool'), what='source'); ic.text(src['label'], 'source.label', 120); ic.text(src['tool'], 'source.tool', 120)
    need(not any(x in src['label'] + src['tool'] for x in ('/', '\\', ':')), 'IMPORT_SOURCE_LABEL_IS_A_PATH: name the source, not where it is')
    need(isinstance(m['characters'], list) and 0 < len(m['characters']) <= 500, 'MASTER_PACKAGE_INVALID: characters')
    import_id = 'MAS_' + ic.sha(pkg.manifest_bytes)[:24]
    chars, seen = [], set()
    for i, c in enumerate(m['characters']):
        what = f'characters[{i}]'; ic.keys(c, ('id', 'name', 'files'), ('role', 'description'), what)
        need(isinstance(c['id'], str) and authoring.CHAR_ID.match(c['id']) is not None and c['id'] not in seen, f'CHARACTER_ID_INVALID_OR_DUPLICATE: {what}'); seen.add(c['id'])
        ic.text(c['name'], f'{what}.name', 120)
        for f in ('role', 'description'):
            if f in c: ic.text(c[f], f'{what}.{f}', 2000)
        need(isinstance(c['files'], list) and 0 < len(c['files']) <= 200, f'MASTER_PACKAGE_INVALID: {what}.files'); files = []
        for k, f in enumerate(c['files']):
            fw = f'{what}.files[{k}]'; ic.keys(f, ('file', 'sha256', 'role'), ('label', 'status', 'authority', 'recorded_path'), fw)
            data = pkg.bound({'file': f['file'], 'sha256': f['sha256']}, fw); img, fmt, _ = authoring.read_image_bytes(data, MAX_IMAGE); authoring.upright(img)
            if 'recorded_path' in f: ic.relative_record_path(f['recorded_path'], f'{fw}.recorded_path')
            e = entry('assets/masters/' + ic.sha(img) + authoring.ART_TYPES[fmt], ic.sha(img), f['role'], f.get('label'), f.get('status'), f.get('authority'))
            if 'authority' in e: e['authority'].update(import_id=import_id, package_source=f"{src['label']} ({src['tool']})")  # which import said so, not only what it said
            files.append({'entry': e, 'bytes': img, 'format': fmt, 'name': Path(f['file']).name, 'recorded_path': f.get('recorded_path')})
        need(len({json.dumps(x['entry'], sort_keys=True) for x in files}) == len(files), f'MASTER_FILE_DUPLICATE: {what}')
        chars.append({'id': c['id'], 'name': c['name'], 'role': c.get('role'), 'description': c.get('description'), 'files': files})
    return {'package': pkg, 'source': src, 'characters': chars, 'import_id': import_id}


def report(plan):
    return {'valid': True, 'import_id': plan['import_id'],
            'characters': [{'id': c['id'], 'files': [{k: x['entry'].get(k) for k in ('role', 'status', 'label')} for x in c['files']]} for c in plan['characters']],
            'note': 'Valid is not approved. SELECTED and APPROVED are imported labels, not Studio decisions; nothing is appointed.'}


def import_masters(root, folder):
    w = authoring.open_project(root); plan = validate(folder); _, m = authoring._masters(w); out = []
    for c in plan['characters']:  # every check before anything is written
        need(c['id'] not in m['masters'] or m['masters'][c['id']]['name'] == c['name'], f"MASTER_CHARACTER_DIFFERS: {c['id']} is {m['masters'].get(c['id'], {}).get('name')} in this comic, not {c['name']}; nothing was imported")
    for c in plan['characters']:
        new = c['id'] not in m['masters']
        if new: m['masters'][c['id']] = {'name': c['name'], 'role': c['role'] or '', 'description': c['description'] or '', 'assets': []}
        added = 0
        for f in c['files']:
            r = authoring.store_image(w, f['bytes'], f['format'], 'masters', f['name'])
            need((r['path'], r['sha256']) == (f['entry']['path'], f['entry']['sha256']), 'MASTER_IMAGE_STORE_DIFFERS')
            added += add(m, c['id'], f['entry'])
        out.append({'id': c['id'], 'created': new, 'files_added': added})
    authoring._save(w, m)
    return {'import_id': plan['import_id'], 'characters': out, 'note': 'Files kept byte for byte. SELECTED and APPROVED are imported labels with their source; the Studio decided nothing.'}


def run(a):
    if a.sub == 'import-check': return report(validate(a.package))
    return import_masters(a.project, a.package)
