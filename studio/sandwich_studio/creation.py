"""Direct HUMAN creation in the Studio, without an assistant (WP04, WP05). Each one goes through the same validated
writer that the agent operations use, and is recorded as the HUMAN's:

  story_draft   the story written in the Studio becomes a story proposal (a handoff package made here), exactly like
                an imported one; appointing it stays a separate HUMAN decision (/human/story, one window)
  character     a new character in the library (authoring.add_character)
  entity        a new group, location or prop (library.add_entity)
  document      a new document, with its first version if text is given (documents.Store)
  reference     an image the HUMAN chose, as a CANDIDATE reference of a library entry (authoring.add_reference)

Nothing here appoints, selects or approves anything."""
import json, re, secrets, shutil
from pathlib import Path
from . import story as story_mod, documents as doc_mod, authoring, library
from .workspace import need

DRAFT = 'STUDIO_STORY'  # the draft lineage of a story written in the Studio (a new one; an edited story keeps its own)
NAME = re.compile(r'^[A-Za-z0-9][A-Za-z0-9 ._-]{0,80}$')


def _text(v, limit=4000):
    return v.strip() if isinstance(v, str) and v.strip() else None


def story_draft(root, body):
    """Build a handoff package from what the HUMAN wrote and propose it. An edit of the appointed story keeps its draft
    lineage and the next handoff version; the files the Studio does not edit (visual notes) are carried over unchanged."""
    S = story_mod.Store(root); cur = S.current(); s = body.get('story')
    need(isinstance(s, dict), 'STORY_DRAFT_INVALID'); need(body.get('base_version') == (cur and cur['version_id']), 'STALE_STORY_APPOINTMENT_RELOAD: another story was appointed in the meantime; open Story again')
    old = cur['version'] if cur else None; om = old['manifest'] if old else {}
    m = {'schema': story_mod.SCHEMA, 'draft_id': om.get('draft_id') or DRAFT, 'handoff_version': (om.get('handoff_version') or 0) + 1, 'project_title': _text(s.get('project_title'), 120) or '',
         'characters': [], 'scenes': [], 'human_confirmation': {'status': 'UNCONFIRMED', 'note': 'Written by the HUMAN in the Studio. Appointing it is a separate decision.'}}
    files = {}
    for k in ('premise', 'notes'):
        if _text(s.get(k)): m[k] = _text(s.get(k))
    if _text(s.get('synopsis')): m['synopsis'] = 'synopsis.md'; files['synopsis.md'] = _text(s['synopsis']) + '\n'
    if om.get('visual_notes'): m['visual_notes'] = om['visual_notes']; files[om['visual_notes']] = old['files'][om['visual_notes']].decode('utf-8')
    if om.get('source_documents'): m['source_documents'] = om['source_documents']
    for c in s.get('characters') or []:
        need(isinstance(c, dict), 'STORY_DRAFT_INVALID'); m['characters'].append({'id': c.get('id'), 'name': c.get('name'), **{k: c[k].strip() for k in ('role', 'description') if _text(c.get(k))}})
    for sc in s.get('scenes') or []:
        need(isinstance(sc, dict), 'STORY_DRAFT_INVALID'); x = {'id': sc.get('id'), 'order': sc.get('order'), 'title': sc.get('title'), 'dialogue': [{'id': d.get('id'), 'speaker': d.get('speaker'), 'text': d.get('text')} for d in sc.get('dialogue') or [] if isinstance(d, dict)]}
        if _text(sc.get('text')): x['content'] = f'scenes/{sc.get("id")}.md'; files[x['content']] = _text(sc['text']) + '\n'
        m['scenes'].append(x)
    if s.get('page_plan'): m['page_plan'] = s['page_plan']
    tmp = Path(root) / 'cache' / 'story-drafts' / secrets.token_hex(8); tmp.mkdir(parents=True)
    try:
        for rel, t in files.items():
            need(story_mod.REL.match(rel) is not None, 'HANDOFF_FILE_NAME_INVALID: ' + rel[:60]); (tmp / rel).parent.mkdir(parents=True, exist_ok=True); (tmp / rel).write_text(t, encoding='utf-8', newline='\n')
        (tmp / story_mod.MANIFEST).write_text(json.dumps(m, indent=1, ensure_ascii=False), encoding='utf-8')
        return dict(S.propose(tmp, actor='HUMAN'), handoff_version=m['handoff_version'], draft_id=m['draft_id'])
    finally: shutil.rmtree(tmp, ignore_errors=True)


def character(root, body): return authoring.add_character(root, body.get('id'), body.get('name'), _text(body.get('role')), _text(body.get('description')))


def entity(root, body):
    need(body.get('kind') in ('GROUP', 'LOCATION', 'PROP'), 'LIBRARY_KIND_INVALID: GROUP, LOCATION or PROP')
    return library.add_entity(root, body.get('id'), body['kind'], body.get('name'), _text(body.get('description')), _text(body.get('members')))


def document(root, body):
    S = doc_mod.Store(root); r = S.create(body.get('id'), body.get('type'), body.get('title'), _text(body.get('language')), actor='HUMAN', category=_text(body.get('category')))
    text = body.get('text')
    if isinstance(text, str) and text.strip(): r = dict(r, first_version=S.add_version(body['id'], text.encode('utf-8'), _text(body.get('label')) or 'v1', 'HUMAN', source={'kind': 'HUMAN_EDIT'}))
    return r


def reference(root, entity_id, data, name, role=None, label=None):
    """An image the HUMAN chose for a library entry: kept as a CANDIDATE for its role; the HUMAN rules on it separately."""
    need(isinstance(name, str) and NAME.match(name) is not None, 'IMAGE_NAME_INVALID'); suffix = Path(name).suffix.lower(); need(suffix in ('.png', '.jpg', '.jpeg'), 'IMAGE_TYPE_NOT_ALLOWED: PNG or JPEG')
    tmp = Path(root) / 'cache' / 'uploads' / (secrets.token_hex(8) + suffix); tmp.parent.mkdir(parents=True, exist_ok=True); tmp.write_bytes(data)
    try: return authoring.add_reference(root, entity_id, str(tmp), _text(role), _text(label))
    finally: tmp.unlink(missing_ok=True)
