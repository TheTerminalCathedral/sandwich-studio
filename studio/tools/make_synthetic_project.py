"""Create the independently authored synthetic demo project (deterministic).

Usage: python tools/make_synthetic_project.py <font-dir> <destination-project-root>

<font-dir> must contain ComicNeue-Regular.ttf and OFL.txt (SIL Open Font License 1.1).
All artwork is drawn here from plain geometric shapes; no external images are used.
"""
import hashlib, json, shutil, sys
from pathlib import Path
from PIL import Image, ImageDraw
from fontTools.ttLib import TTFont

FONT_FILE = 'ComicNeue-Regular.ttf'
FONT_UPSTREAM = 'https://raw.githubusercontent.com/google/fonts/869789e84da92782c144d83d69b64cec54905b5f/ofl/comicneue/'
DIALOGUE = 'Morning! Is the coffee ready yet?'
PX_TO_PT = 0.5
ART_SIZE = (954, 1476)          # 477 x 738 pt at 0.5 pt/px
ART_RECT = [9.0, 9.0, 477.0, 738.0]
P1 = [40, 40, 874, 620]          # source px: x, y, w, h
P2 = [40, 700, 874, 736]


def canonical(v): return json.dumps(v, sort_keys=True, separators=(',', ':'), ensure_ascii=False, allow_nan=False).encode()
def digest(v): return hashlib.sha256(canonical(v)).hexdigest().upper()
def sha(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest().upper()
def write(p, v): p.parent.mkdir(parents=True, exist_ok=True); p.write_text(json.dumps(v, indent=1, ensure_ascii=False) + '\n', encoding='utf-8')


def art(path):
    im = Image.new('RGB', ART_SIZE, (250, 250, 248)); d = ImageDraw.Draw(im)
    for x, y, w, h in (P1, P2):
        d.rectangle([x, y, x + w, y + h], fill=(236, 240, 243), outline=(40, 40, 40), width=6)
    x, y, w, h = P1
    d.rectangle([x + 3, y + h - 140, x + w - 3, y + h - 3], fill=(205, 212, 200))          # floor
    d.rectangle([x + 60, y + h - 330, x + 300, y + h - 140], fill=(190, 170, 150), outline=(60, 60, 60), width=4)  # table
    d.ellipse([x + 140, y + h - 380, x + 190, y + h - 330], fill=(120, 120, 130), outline=(40, 40, 40), width=3)  # mug
    cx, cy = x + 600, y + 240                                                               # figure head centre
    d.ellipse([cx - 60, cy - 60, cx + 60, cy + 60], fill=(214, 196, 178), outline=(40, 40, 40), width=4)
    d.ellipse([cx - 25, cy - 12, cx - 13, cy], fill=(40, 40, 40)); d.ellipse([cx + 13, cy - 12, cx + 25, cy], fill=(40, 40, 40))
    d.arc([cx - 22, cy + 5, cx + 22, cy + 35], 20, 160, fill=(40, 40, 40), width=3)
    d.rounded_rectangle([cx - 80, cy + 70, cx + 80, cy + 300], radius=30, fill=(120, 150, 180), outline=(40, 40, 40), width=4)
    x, y, w, h = P2
    d.line([x + 40, y + h - 120, x + w - 40, y + h - 120], fill=(150, 150, 150), width=5)
    im.save(path, format='PNG', optimize=True)


def pt_box(px_box):  # source px box (absolute) -> panel-local pt box for P1
    x, y, w, h = px_box; return [round((x - P1[0]) * PX_TO_PT, 4), round((y - P1[1]) * PX_TO_PT, 4), round(w * PX_TO_PT, 4), round(h * PX_TO_PT, 4)]


def main(font_dir, dest):
    font_dir = Path(font_dir); dest = Path(dest)
    if dest.exists() and any(dest.iterdir()): raise SystemExit('destination exists and is not empty')
    fonts = dest / 'fonts/comic-neue'; fonts.mkdir(parents=True)
    for name in (FONT_FILE, 'OFL.txt'): shutil.copyfile(font_dir / name, fonts / name)
    write(fonts / 'PROVENANCE.json', {'family': 'Comic Neue', 'release': TTFont(fonts / FONT_FILE)['name'].getDebugName(5), 'license': 'OFL-1.1',
        'fonts': [{'filename': FONT_FILE, 'style': 'Regular', 'sha256': sha(fonts / FONT_FILE), 'source_url': FONT_UPSTREAM + FONT_FILE}],
        'license_source_url': FONT_UPSTREAM + 'OFL.txt'})
    (dest / 'art').mkdir(); art(dest / 'art/PAGE_001_ART.png')
    write(dest / 'lettering/LETTERING_STYLE.json', {'schema': 'SANDWICH_LETTERING_STYLE/v0.1', 'recommended_text_size': {'value_pt': 9.0}, 'recommended_padding_pt': 3.8})
    style = {'path': 'lettering/LETTERING_STYLE.json', 'sha256': sha(dest / 'lettering/LETTERING_STYLE.json')}
    font = {'path': 'fonts/comic-neue/' + FONT_FILE, 'sha256': sha(fonts / FONT_FILE)}
    write(dest / 'sandwich-project.json', {'schema': 'SANDWICH_STUDIO_PROJECT/v0.1-EXPERIMENT', 'project_id': 'DEMO_PROJECT_001', 'title': 'Synthetic demo project',
        'lettering': {'style': style, 'font': font}, 'pages': {'PAGE_001': {'workspace': 'pages/PAGE_001'}}})
    # Technical test qualification: exact glyph coverage of the project's dialogue corpus. Not a typographic appointment.
    cmap = TTFont(fonts / FONT_FILE).getBestCmap(); missing = sorted({c for c in DIALOGUE if ord(c) not in cmap})
    assert not missing, missing
    write(dest / 'fonts/FONT_TEST_QUALIFICATION.json', [{'font_sha256': font['sha256'], 'status': 'QUALIFIED_FOR_TEST_USE', 'scope': 'GLYPH_COVERAGE_OF_PROJECT_DIALOGUE_ONLY',
        'corpus_sha256': hashlib.sha256(DIALOGUE.encode()).hexdigest().upper()}])
    page = dest / 'pages/PAGE_001'
    write(page / 'DIALOGUE_BINDING.json', {'schema': 'SANDWICH_DIALOGUE_BINDING/v0.1', 'page': 'PAGE_001', 'entries': [{'entry_id': 'PAGE_001_P1_B1', 'panel': 1, 'reading_order': 1, 'speaker': 'Character A', 'text': DIALOGUE}]})
    write(page / 'FONT_SOURCE_BINDING.json', {'scope': 'PROJECT_TEST_FONTS', 'qualified_regular_evidence': 'fonts/FONT_TEST_QUALIFICATION.json',
        'manifests': [{'path': 'fonts/comic-neue/PROVENANCE.json', 'sha256': sha(fonts / 'PROVENANCE.json')}]})
    head_px = [P1[0] + 600 - 60, P1[1] + 240 - 60, 120, 120]; face_px = [P1[0] + 600 - 40, P1[1] + 240 - 30, 80, 70]
    reg = {'schema': 'SANDWICH_PAGE_REGISTRATION/v0.1', 'status': 'SYNTHETIC_FIXTURE', 'currentness': 'FIXTURE',
           'source': {'path': 'art/PAGE_001_ART.png', 'sha256': sha(dest / 'art/PAGE_001_ART.png')}, 'source_dimensions': list(ART_SIZE),
           'art_rect_bleed_pt': ART_RECT, 'source_to_trim_pt': {'mode': 'UNIFORM_CONTAIN_NO_STRETCH', 'scale': [PX_TO_PT, PX_TO_PT], 'translation': ART_RECT[:2], 'crop': None, 'aspect_correction': 1},
           'production': {'trim_pt': [477, 738], 'bleed_pt': [9, 9], 'dpi': 400},
           'panels': {f'P{i}': {'source_bounds': b, 'dimensions_pt': [b[2] * PX_TO_PT, b[3] * PX_TO_PT], 'origin_bleed_pt': [ART_RECT[0] + b[0] * PX_TO_PT, ART_RECT[1] + b[1] * PX_TO_PT]} for i, b in ((1, P1), (2, P2))}}
    text_sha = hashlib.sha256(DIALOGUE.encode()).hexdigest().upper()
    state = {'schema': 'HUMAN_EXPRESSIVE_LETTERING_PLAN/v0.1-RESEARCH', 'page': 'PAGE_001', 'status': 'TEST_ONLY', 'registration': reg, 'registration_hash': digest(reg),
             'style': style, 'font': font, 'font_pt': 9.0, 'padding_pt': 3.8, 'expressive_overrides': {'font_family': {}, 'font_size_micropt': {}},
             'regions': [{'id': 'P1_CHARACTER_A_HEAD', 'panel': 'P1', 'kind': 'SPEAKER_TARGET', 'bbox_pt': pt_box(head_px), 'authority': 'SYNTHETIC_FIXTURE'},
                         {'id': 'P1_CHARACTER_A_FACE', 'panel': 'P1', 'kind': 'CRITICAL_PROTECTED_FEATURE', 'bbox_pt': pt_box(face_px), 'authority': 'SYNTHETIC_FIXTURE'}],
             'balloons': [{'id': 'PAGE_001_P1_B1', 'panel': 'P1', 'speaker': 'Character A', 'text': DIALOGUE, 'order': 1, 'target_id': 'P1_CHARACTER_A_HEAD',
                           'origin_micropt': [130000000, 18000000], 'width_micropt': 150000000, 'tail_tip_micropt': None, 'body_scale_ppm': 1000000,
                           'locks': {'position': False, 'width': False, 'tail_tip': False, 'tail_attachment': False, 'body_scale': False}, 'protected_properties': [],
                           'provenance': {'position': 'FIXTURE', 'width': 'FIXTURE', 'tail_tip': 'AUTO', 'dialogue': 'FIXTURE', 'auto_eligible': True},
                           'expressive': {'balloon_style': 'NORMAL', 'spans': [], 'text_sha256': text_sha}}]}
    write(page / 'INITIAL_STATE.json', state)
    print('synthetic project written:', dest)


if __name__ == '__main__':
    main(*sys.argv[1:3])
