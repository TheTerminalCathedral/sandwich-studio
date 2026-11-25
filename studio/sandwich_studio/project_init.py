"""Create a new Studio project root (generic skeleton, or the fictional demo "The Kettle Lighthouse").

Everything written here is project data: it lives under the explicit project root, never inside the product
installation, and uses only relative paths. Refuses a non-empty destination, so it can never overwrite a project.
The demo content (story, characters, artwork, dialogue) is original and generated deterministically below."""
import hashlib, json, os, re, shutil, subprocess, sys, time
from pathlib import Path
from sandwich_lettering import draft_store, safe_files
from sandwich_lettering.english import said
from .workspace import STUDIO_SCHEMA, PRODUCT_ROOT, DIRS, digest, sha

FONT_SRC = PRODUCT_ROOT / 'examples' / 'synthetic-connected-project' / 'fonts' / 'comic-neue'
FACES = {'Regular': 'ComicNeue-Regular.ttf', 'Bold': 'ComicNeue-Bold.ttf', 'Italic': 'ComicNeue-Italic.ttf', 'Bold Italic': 'ComicNeue-BoldItalic.ttf'}
FONT_UPSTREAM = 'https://raw.githubusercontent.com/google/fonts/869789e84da92782c144d83d69b64cec54905b5f/ofl/comicneue/'
PX = 0.5; ART_SIZE = (954, 1476); ART_RECT = [9.0, 9.0, 477.0, 738.0]
PANELS = {'P1': [40, 40, 874, 620], 'P2': [40, 700, 874, 736]}  # source px: x, y, w, h
ID_RE = re.compile(r'^[A-Z][A-Z0-9_]{2,47}$')


class InitError(ValueError):
    pass


def text(v): return (json.dumps(v, indent=1, ensure_ascii=False) + '\n').encode('utf-8')


def write(p, v):
    p.parent.mkdir(parents=True, exist_ok=True); draft_store.durable(p, text(v))


def ref(root, rel): return {'path': rel, 'sha256': sha(root / rel)}


def skeleton(dest, project_id, display_name, final_place=None):
    dest = Path(dest).resolve()
    if not ID_RE.match(project_id or ''): raise InitError('PROJECT_ID_INVALID: use 3-48 characters A-Z, 0-9, _ starting with a letter')
    if not isinstance(display_name, str) or not display_name.strip() or len(display_name) > 120: raise InitError('DISPLAY_NAME_INVALID')
    if dest.is_relative_to(PRODUCT_ROOT): raise InitError('PROJECT_INSIDE_PRODUCT: choose a folder outside the product installation')
    if dest.exists() and any(dest.iterdir()): raise InitError('DESTINATION_NOT_EMPTY: a project is never overwritten')
    for d in DIRS: (dest / d).mkdir(parents=True, exist_ok=True)
    fonts = dest / 'assets/fonts/comic-neue'; fonts.mkdir(parents=True)
    for name in list(FACES.values()) + ['OFL.txt']: shutil.copyfile(FONT_SRC / name, fonts / name)
    from fontTools.ttLib import TTFont
    write(fonts / 'PROVENANCE.json', {'family': 'Comic Neue', 'release': TTFont(fonts / FACES['Regular'])['name'].getDebugName(5), 'license': 'OFL-1.1',
          'fonts': [{'filename': f, 'style': s, 'sha256': sha(fonts / f), 'source_url': FONT_UPSTREAM + f} for s, f in FACES.items()], 'license_source_url': FONT_UPSTREAM + 'OFL.txt'})
    write(dest / 'sources/lettering/LETTERING_STYLE.json', {'schema': 'SANDWICH_LETTERING_STYLE/v0.1', 'recommended_text_size': {'value_pt': 9.0}, 'recommended_padding_pt': 3.8})
    (dest / 'sources/story').mkdir(parents=True); (dest / 'sources/masters').mkdir(parents=True)
    (dest / 'sources/story/SCENE.md').write_text(f'# {display_name}\n\nNo scene has been written yet.\n', encoding='utf-8')
    write(dest / 'sources/story/PAGE_PLAN.json', {'schema': 'SANDWICH_PAGE_PLAN/v0.1', 'pages': {}})
    write(dest / 'sources/masters/MASTERS.json', {'schema': 'SANDWICH_MASTERS/v0.1', 'masters': {}})
    config = {'schema': 'SANDWICH_STUDIO_PROJECT/v0.1-EXPERIMENT', 'project_id': project_id, 'title': display_name,
              'lettering': {'style': ref(dest, 'sources/lettering/LETTERING_STYLE.json'), 'font': ref(dest, 'assets/fonts/comic-neue/' + FACES['Regular'])},
              'pages': {}, 'studio': {'schema': STUDIO_SCHEMA, 'display_name': display_name, 'directories': {d: d for d in DIRS}}}
    save_config(dest, config)
    from .upgrade import NOTE, note_text  # a fresh Codex conversation in this folder finds its way
    for name in (NOTE, 'AGENTS.md'): (dest / name).write_text(note_text(project_id, final_place or dest), encoding='utf-8')
    return dest, config


COMMIT = 'PROJECT_COMMIT.next.json'


SCHEMA = 'SANDWICH_PROJECT_COMMIT/v2'
OPERATION = 'CHARACTER_CATALOG_CHANGE'
MAX_RECORD = 64 * 1024 * 1024


def sha_of(b): return hashlib.sha256(b).hexdigest().upper()


def pending(root):
    """What an interrupted change of the character catalog left behind: (state, reason, bytes). Reads only.

    sandwich-project.json alone is the committed project; it binds its catalog by hash and is replaced in one step. The
    record beside it has NO authority: it can never bring a change in. At most it gives back the catalog bytes that the
    committed project itself binds, proved by their hash.
      NONE      nothing is waiting
      UNDO      not committed; `bytes` are the committed catalog if it must be put back, otherwise None
      DONE      committed; only the record is left
      REFUSED   not a record of this project in this state: damaged, altered, forged, or of another program version
    A file that cannot be read right now raises OSError: that proves nothing."""
    from sandwich_lettering.project import inside
    root = Path(root); j = root / 'cache' / COMMIT
    if not os.path.lexists(j): return 'NONE', None, None
    if j.is_symlink() or not j.is_file() or j.parent.is_symlink(): return 'REFUSED', 'it is not an ordinary file', None
    if j.stat().st_size > MAX_RECORD: return 'REFUSED', 'it is too large', None
    raw = j.read_bytes(); cfg = (root / 'sandwich-project.json').read_bytes(); now = json.loads(cfg.decode('utf-8')); bound = now['studio']['masters']
    try:
        q = json.loads(raw.decode('utf-8'))
        if q['schema'] != SCHEMA: return 'REFUSED', 'it was not written by this program version', None
        m = q['masters']; old = m['before_text'].encode('utf-8')
        if set(q) != {'schema', 'operation', 'request', 'project_id', 'base_config', 'next_config', 'masters'} or set(m) != {'path', 'before', 'after', 'before_text'}: return 'REFUSED', 'it is not complete', None
        if q['project_id'] != now['project_id']: return 'REFUSED', 'it names another project', None
        if q['operation'] != OPERATION: return 'REFUSED', 'it names an operation that is not allowed', None
        if not re.fullmatch(r'[0-9a-f]{32}', q['request']) or not all(re.fullmatch(r'[0-9A-F]{64}', x) for x in (q['base_config'], q['next_config'], m['before'], m['after'])): return 'REFUSED', 'its request or revision is not valid', None
        if m['path'] != bound['path'] or sha_of(old) != m['before'] or q['base_config'] == q['next_config'] or m['before'] == m['after']: return 'REFUSED', 'its content does not match what it states', None
    except (ValueError, KeyError, TypeError, AttributeError, RecursionError): return 'REFUSED', 'it is damaged', None
    try: here = sha_of(inside(root, bound['path'], 'character catalog').read_bytes()); at = sha_of(cfg)
    except FileNotFoundError: return 'REFUSED', 'the character catalog it belongs to is missing', None
    except ValueError: return 'REFUSED', 'the character catalog is not inside the project', None
    if at == q['base_config'] and m['before'] == bound['sha256'] and here in (m['before'], m['after']): return 'UNDO', None, old if here != m['before'] else None
    if at == q['next_config'] and here == m['after'] == bound['sha256']: return 'DONE', None, None
    return 'REFUSED', 'it does not belong to the project as it stands', None


def recover(root, keep=True):
    """Settle such a leftover (under the writer lock): the committed project stands. A refused record is kept aside as
    evidence and changes nothing. If a file is held by another program, OSError is raised and everything stays."""
    root = Path(root); j = root / 'cache' / COMMIT; state, _, old = pending(root)
    if state == 'NONE': return None
    if state == 'REFUSED': safe_files.move(j, j.with_name(f'PROJECT_COMMIT.set-aside-{time.time_ns()}.json')); return state
    if old is not None:
        f = root / json.loads((root / 'sandwich-project.json').read_bytes())['studio']['masters']['path']; mark = f'PROJECT_COMMIT.undone-{time.time_ns()}'
        if keep: draft_store.durable(j.with_name(mark + '.catalog.json'), f.read_bytes())  # what is taken back stays to look at: a record cannot prove who wrote it
        draft_store.durable(f, old)
        if keep: safe_files.move(j, j.with_name(mark + '.json')); return state
    safe_files.remove(j); return state


def refused(root):
    """Pending changes and steps that were refused and kept aside (paths in the project)."""
    root = Path(root)
    return sorted(x.relative_to(root).as_posix() for g in ('cache/PROJECT_COMMIT.set-aside-*', 'reviews/*/REFUSED_*.json', 'reviews/*/final/REFUSED_*.json', 'pages/*/draft/commit.refused-*', 'pages/*/draft/commit.damaged-*') for x in root.glob(g) if not (x.name.startswith('commit.refused-') and draft_store.used_aside(x)))


def settle(root):
    """Before anything reads the project to change it: undo an earlier interrupted change, or say what stands in the way."""
    from . import problems
    try: return recover(root)
    except OSError as ex: raise InitError('PROJECT_CHANGE_NOT_FINISHED: an earlier interrupted change must be undone first. ' + problems.explain(ex)) from None


def save_config(dest, config, masters=None, build=False):
    """Commit a change of the project. The one commit step is the replacement of sandwich-project.json: before it nothing
    has changed, after it everything has. The caller has read the project after `settle`. `config` is not modified.
    build=True: a project folder that is still being made (its sources are bound as they are)."""
    from . import problems
    from sandwich_lettering.project import inside
    dest = Path(dest); cfg = dest / 'sandwich-project.json'; new = json.loads(json.dumps(config)); st = new['studio']
    if build or not cfg.exists():
        rel = (st.get('masters') or {}).get('path') or 'sources/masters/MASTERS.json'
        st['story'] = {'title': new['title'], 'scene': ref(dest, 'sources/story/SCENE.md'), 'page_plan': ref(dest, 'sources/story/PAGE_PLAN.json')}; st['masters'] = ref(dest, rel)
        return draft_store.durable(cfg, text(new))
    if settle(dest) == 'UNDO': raise InitError('PROJECT_CHANGED_MEANWHILE: an earlier interrupted change was undone first; this one was not made. Try again.')
    j = dest / 'cache' / COMMIT
    try:
        base = cfg.read_bytes(); now = json.loads(base.decode('utf-8'))
        if now['project_id'] != new['project_id']: raise InitError('PROJECT_ID_MISMATCH: another project is in this folder')
        bound = now['studio']['masters']; st['story'], st['masters'] = now['studio']['story'], dict(bound); f = mb = old = None
        if masters is not None:
            f = inside(dest, bound['path'], 'character catalog'); old = f.read_bytes(); mb = text(masters)
            if sha_of(old) != bound['sha256']: raise InitError('CHARACTER_CATALOG_ALTERED: the character catalog was changed outside the Studio, so it is not built on. Nothing was changed. Restore a backup or an upgrade snapshot into a new folder.')
            st['masters']['sha256'] = sha_of(mb)
        nb = text(new)
        if nb == base: return None
        if mb is not None and mb != old:
            j.parent.mkdir(exist_ok=True)
            draft_store.durable(j, json.dumps({'schema': SCHEMA, 'operation': OPERATION, 'request': os.urandom(16).hex(), 'project_id': new['project_id'], 'base_config': sha_of(base), 'next_config': sha_of(nb),
                                               'masters': {'path': bound['path'], 'before': sha_of(old), 'after': sha_of(mb), 'before_text': old.decode('utf-8')}}, ensure_ascii=False).encode('utf-8'))
            draft_store.durable(f, mb)
        draft_store.durable(cfg, nb)
    except OSError as ex:
        why = problems.explain(ex)
        try: recover(dest, keep=False)
        except OSError: raise InitError('PROJECT_CHANGE_NOT_MADE: the change was not made and is undone completely at the next command or start. ' + why) from None
        raise InitError('PROJECT_CHANGE_NOT_MADE: nothing was changed; your work is safe. ' + why) from None
    try: safe_files.remove(j, True)
    except (OSError, ValueError): pass  # committed; the record says so and is removed at the next command or start


# ---------------------------------------------------------------------------------------------------------------
# Demo: "The Kettle Lighthouse" — original fictional content.
SCENE = """# The Kettle Lighthouse

## Scene 1 — Fog at the lantern

A small lighthouse on a rocky point. Thick fog rolls in at dusk.
**Ottilie Brask**, the keeper, climbs to the lantern room and finds the fog horn silent.
**Pim**, a seagull who has lived on the gallery rail for years, watches with interest.

1. Ottilie discovers the horn is broken again and calls for Pim.
2. Pim insists it is not his fault this time.
3. Ottilie decides to try the spare kettle instead.

## Scene 2 — The kettle signal

On the gallery, Ottilie sets a huge copper kettle on the stove. Pim is sceptical.
The kettle whistles across the bay, and somewhere out in the fog a boat answers.
"""
CHARACTERS = {
    'OTTILIE_BRASK': {'name': 'Ottilie Brask', 'role': 'Lighthouse keeper', 'description': 'Practical, stubborn, wears a yellow oilskin coat and a grey knitted cap.'},
    'PIM': {'name': 'Pim', 'role': 'Seagull', 'description': 'A large white-and-grey gull with an orange beak and strong opinions.'}}
def _span(text, words, style): i = text.index(words); return {'start': i, 'end': i + len(words), 'style': style}


PAGES = [
    ('PAGE_001', 'Fog at the lantern', 'Scene 1', ['OTTILIE_BRASK', 'PIM'], [
        ('P1', 'OTTILIE_BRASK', 'Pim! The fog horn is broken again.', [{'start': 0, 'end': 4, 'style': 'BOLD'}], [40000000, 20000000], 150000000, [238000000, 92000000]),
        ('P1', 'PIM', 'Squawk? Not my fault this time.', [_span('Squawk? Not my fault this time.', 'this time.', 'ITALIC')], [270000000, 24000000], 120000000, [340000000, 120000000]),
        ('P2', 'OTTILIE_BRASK', 'Then help me find the spare kettle.', [], [60000000, 30000000], 140000000, None)]),
    ('PAGE_002', 'The kettle signal', 'Scene 2', ['OTTILIE_BRASK', 'PIM'], [
        ('P1', 'PIM', 'Why a kettle?', [], [300000000, 30000000], 90000000, None),
        ('P1', 'OTTILIE_BRASK', 'It whistles louder than any horn on this coast.', [_span('It whistles louder than any horn on this coast.', 'louder', 'BOLD')], [40000000, 40000000], 150000000, None),
        ('P2', 'PIM', 'Listen. Someone answered!', [], [250000000, 40000000], 120000000, None)])]
# per page/panel: speaker head boxes in absolute source px
HEADS = {('PAGE_001', 'P1'): {'OTTILIE_BRASK': [420, 300, 110, 110], 'PIM': [640, 360, 90, 70]}, ('PAGE_001', 'P2'): {'OTTILIE_BRASK': [200, 1000, 110, 110]},
         ('PAGE_002', 'P1'): {'PIM': [680, 330, 90, 70], 'OTTILIE_BRASK': [260, 300, 110, 110]}, ('PAGE_002', 'P2'): {'PIM': [560, 1050, 90, 70]}}


def _draw_page(path, page_id):
    from PIL import Image, ImageDraw
    im = Image.new('RGB', ART_SIZE, (248, 247, 242)); d = ImageDraw.Draw(im)
    for x, y, w, h in PANELS.values(): d.rectangle([x, y, x + w, y + h], fill=(214, 222, 228), outline=(35, 35, 35), width=6)
    for (pg, panel), heads in HEADS.items():
        if pg != page_id: continue
        x, y, w, h = PANELS[panel]
        d.rectangle([x + 3, y + h - 120, x + w - 3, y + h - 3], fill=(120, 126, 132))  # rocks / gallery floor
        if page_id == 'PAGE_001' and panel == 'P1':  # lantern room
            d.polygon([(x + 690, y + 120), (x + 800, y + 120), (x + 780, y + 420), (x + 710, y + 420)], fill=(238, 222, 160), outline=(40, 40, 40))
        if page_id == 'PAGE_002' and panel == 'P1':  # copper kettle on a stove
            d.rectangle([x + 420, y + h - 260, x + 600, y + h - 120], fill=(70, 70, 75)); d.ellipse([x + 440, y + h - 360, x + 580, y + h - 250], fill=(196, 120, 72), outline=(40, 40, 40), width=4)
        for who, (hx, hy, hw, hh) in heads.items():
            if who == 'OTTILIE_BRASK':
                d.ellipse([hx, hy, hx + hw, hy + hh], fill=(226, 196, 170), outline=(40, 40, 40), width=4)
                d.pieslice([hx - 6, hy - 30, hx + hw + 6, hy + 50], 180, 360, fill=(120, 120, 128))  # cap
                d.rounded_rectangle([hx - 30, hy + hh + 6, hx + hw + 30, hy + hh + 220], radius=26, fill=(236, 196, 40), outline=(40, 40, 40), width=4)  # oilskin
            else:
                d.ellipse([hx, hy, hx + hw, hy + hh], fill=(250, 250, 250), outline=(40, 40, 40), width=4)
                d.polygon([(hx + hw - 6, hy + hh // 2 - 8), (hx + hw + 40, hy + hh // 2), (hx + hw - 6, hy + hh // 2 + 8)], fill=(240, 140, 40))  # beak
                d.ellipse([hx - 40, hy + hh - 10, hx + hw + 10, hy + hh + 90], fill=(200, 204, 210), outline=(40, 40, 40), width=4)  # body
    im.save(path, format='PNG', optimize=True)


def _draw_master(path, mid):
    from PIL import Image, ImageDraw
    im = Image.new('RGB', (480, 480), (248, 247, 242)); d = ImageDraw.Draw(im)
    if mid == 'OTTILIE_BRASK':
        d.ellipse([170, 80, 310, 220], fill=(226, 196, 170), outline=(40, 40, 40), width=5); d.pieslice([160, 40, 320, 140], 180, 360, fill=(120, 120, 128))
        d.rounded_rectangle([130, 230, 350, 460], radius=30, fill=(236, 196, 40), outline=(40, 40, 40), width=5)
    else:
        d.ellipse([110, 200, 380, 400], fill=(200, 204, 210), outline=(40, 40, 40), width=5); d.ellipse([260, 110, 380, 210], fill=(250, 250, 250), outline=(40, 40, 40), width=5)
        d.polygon([(375, 150), (450, 165), (375, 180)], fill=(240, 140, 40))
    im.save(path, format='PNG', optimize=True)


def _box(page_id, panel, px_box):
    px, py = PANELS[panel][:2]; x, y, w, h = px_box
    return [round((x - px) * PX, 4), round((y - py) * PX, 4), round(w * PX, 4), round(h * PX, 4)]


def demo(dest, project_id='KETTLE_LIGHTHOUSE_DEMO', display_name='The Kettle Lighthouse', python=None):
    """Built in a hidden sibling folder and published with one rename, so a failure never leaves a half project."""
    final = Path(dest).resolve()
    if final.is_relative_to(PRODUCT_ROOT): raise InitError('PROJECT_INSIDE_PRODUCT: choose a folder outside the product installation')
    if final.exists() and any(final.iterdir()): raise InitError('DESTINATION_NOT_EMPTY: a project is never overwritten')
    work = final.parent / f'.{final.name}.creating-{os.urandom(6).hex()}'; work.mkdir(parents=True)  # new and its own
    try:
        _demo(work, project_id, display_name, python)
        if final.exists(): final.rmdir()  # empty by the check above; rmdir refuses if anything appeared meanwhile
        os.replace(work, final)
    except BaseException:
        shutil.rmtree(work, ignore_errors=True); raise
    return final


def _demo(dest, project_id, display_name, python):
    dest, config = skeleton(dest, project_id, display_name)
    (dest / 'sources/story/SCENE.md').write_text(SCENE, encoding='utf-8')
    masters = {}
    for mid, c in CHARACTERS.items():
        rel = f'assets/masters/{mid}_REFERENCE.png'; (dest / rel).parent.mkdir(parents=True, exist_ok=True); _draw_master(dest / rel, mid)
        masters[mid] = dict(c, assets=[ref(dest, rel)])
    write(dest / 'sources/masters/MASTERS.json', {'schema': 'SANDWICH_MASTERS/v0.1', 'masters': masters})
    fonts = 'assets/fonts/comic-neue'; style = config['lettering']['style']; font = config['lettering']['font']
    corpus = ''.join(t for *_, lines in PAGES for _, _, t, *_ in lines)
    from fontTools.ttLib import TTFont
    cmap = TTFont(dest / font['path']).getBestCmap()
    if not all(ord(ch) in cmap for ch in corpus): raise InitError('GLYPH_COVERAGE')
    write(dest / 'sources/lettering/FONT_TEST_QUALIFICATION.json', [{'font_sha256': font['sha256'], 'status': 'QUALIFIED_FOR_TEST_USE', 'scope': 'GLYPH_COVERAGE_OF_PROJECT_DIALOGUE_ONLY',
          'corpus_sha256': hashlib.sha256(corpus.encode()).hexdigest().upper()}])
    plan = {}
    for order, (page_id, title, beat, cast, lines) in enumerate(PAGES, 1):
        art_rel = f'assets/art/{page_id}_ART.png'; (dest / art_rel).parent.mkdir(parents=True, exist_ok=True); _draw_page(dest / art_rel, page_id)
        page = dest / 'pages' / page_id
        write(page / 'DIALOGUE_BINDING.json', {'schema': 'SANDWICH_DIALOGUE_BINDING/v0.1', 'page': page_id,
              'entries': [{'entry_id': f'{page_id}_{pn}_B{i + 1}', 'panel': int(pn[1:]), 'reading_order': i + 1, 'speaker': CHARACTERS[who]['name'], 'text': t} for i, (pn, who, t, *_) in enumerate(lines)]})
        write(page / 'FONT_SOURCE_BINDING.json', {'scope': 'PROJECT_TEST_FONTS', 'qualified_regular_evidence': 'sources/lettering/FONT_TEST_QUALIFICATION.json',
              'manifests': [{'path': fonts + '/PROVENANCE.json', 'sha256': sha(dest / fonts / 'PROVENANCE.json')}]})
        reg = {'schema': 'SANDWICH_PAGE_REGISTRATION/v0.1', 'status': 'SYNTHETIC_FIXTURE', 'currentness': 'FIXTURE', 'source': ref(dest, art_rel),
               'source_dimensions': list(ART_SIZE), 'art_rect_bleed_pt': ART_RECT,
               'source_to_trim_pt': {'mode': 'UNIFORM_CONTAIN_NO_STRETCH', 'scale': [PX, PX], 'translation': ART_RECT[:2], 'crop': None, 'aspect_correction': 1},
               'production': {'trim_pt': [477, 738], 'bleed_pt': [9, 9], 'dpi': 400},
               'panels': {k: {'source_bounds': b, 'dimensions_pt': [b[2] * PX, b[3] * PX], 'origin_bleed_pt': [ART_RECT[0] + b[0] * PX, ART_RECT[1] + b[1] * PX]} for k, b in PANELS.items()}}
        regions = [{'id': f'{pn}_{who}_HEAD', 'panel': pn, 'kind': 'SPEAKER_TARGET', 'bbox_pt': _box(page_id, pn, box), 'authority': 'SYNTHETIC_FIXTURE'}
                   for (pg, pn), heads in HEADS.items() if pg == page_id for who, box in heads.items()]
        balloons = []
        for i, (pn, who, t, spans, origin, width, tip) in enumerate(lines):
            balloons.append({'id': f'{page_id}_{pn}_B{i + 1}', 'panel': pn, 'speaker': CHARACTERS[who]['name'], 'text': t, 'order': i + 1, 'target_id': f'{pn}_{who}_HEAD',
                             'origin_micropt': origin, 'width_micropt': width, 'tail_tip_micropt': tip, 'body_scale_ppm': 1000000,
                             'locks': {'position': False, 'width': False, 'tail_tip': False, 'tail_attachment': False, 'body_scale': False}, 'protected_properties': [],
                             'provenance': {'position': 'FIXTURE', 'width': 'FIXTURE', 'tail_tip': 'FIXTURE' if tip else 'AUTO', 'dialogue': 'FIXTURE', 'auto_eligible': True},
                             'expressive': {'balloon_style': 'NORMAL', 'spans': spans, 'text_sha256': hashlib.sha256(t.encode()).hexdigest().upper()}})
        write(page / 'INITIAL_STATE.json', {'schema': 'HUMAN_EXPRESSIVE_LETTERING_PLAN/v0.1-RESEARCH', 'page': page_id, 'status': 'TEST_ONLY', 'registration': reg, 'registration_hash': digest(reg),
              'style': style, 'font': font, 'font_pt': 9.0, 'padding_pt': 3.8, 'expressive_overrides': {'font_family': {}, 'font_size_micropt': {}},
              'regions': regions, 'bubble_connections': {}, 'balloons': balloons})
        config['pages'][page_id] = {'workspace': 'pages/' + page_id, 'title': title, 'order': order, 'story_beat': beat, 'masters': cast}
        plan[page_id] = {'title': title, 'scene': beat, 'dialogue': [{'speaker': CHARACTERS[who]['name'], 'text': t} for _, who, t, *_ in lines]}
    write(dest / 'sources/story/PAGE_PLAN.json', {'schema': 'SANDWICH_PAGE_PLAN/v0.1', 'pages': plan})
    save_config(dest, config, build=True)
    for page_id, *_ in PAGES:  # expressive-face qualification receipt per page (the lettering core's own tool; one engine per process)
        r = subprocess.run([python or sys.executable, '-m', 'sandwich_lettering.qualify_faces', '--project', str(dest), '--page', page_id], cwd=str(PRODUCT_ROOT), capture_output=True, text=True, timeout=600)
        if r.returncode: raise InitError('FACE_QUALIFICATION_FAILED: ' + (r.stderr.strip().splitlines() or ['?'])[-1])
    return dest
