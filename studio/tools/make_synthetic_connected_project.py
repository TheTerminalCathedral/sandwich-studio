"""Create the synthetic CONNECTED/STACKING/FACES demo project (deterministic, independently authored).

Usage: python tools/make_synthetic_connected_project.py <font-dir> <destination-project-root>
<font-dir> must contain ComicNeue-{Regular,Bold,Italic,BoldItalic}.ttf and OFL.txt (SIL OFL 1.1).
Afterwards run:  python -m sandwich_lettering.qualify_faces --project <destination>
"""
import hashlib, json, shutil, sys
from pathlib import Path
from fontTools.ttLib import TTFont
sys.path.insert(0, str(Path(__file__).resolve().parent))
import make_synthetic_project as base

FACES = {'Regular': 'ComicNeue-Regular.ttf', 'Bold': 'ComicNeue-Bold.ttf', 'Italic': 'ComicNeue-Italic.ttf', 'Bold Italic': 'ComicNeue-BoldItalic.ttf'}
LINES = [('PAGE_001_P1_B1', 'Morning! Is the coffee ready yet?', [{'start': 0, 'end': 8, 'style': 'BOLD'}], [40000000, 18000000], 130000000, None),
         ('PAGE_001_P1_B2', 'I could really use a cup.', [{'start': 8, 'end': 14, 'style': 'ITALIC'}], [60000000, 78000000], 120000000, [215000000, 38000000]),
         ('PAGE_001_P1_B3', 'Hello? Anyone?', [], [300000000, 210000000], 90000000, None)]


def main(font_dir, dest):
    font_dir, dest = Path(font_dir), Path(dest)
    if dest.exists() and any(dest.iterdir()): raise SystemExit('destination exists and is not empty')
    fonts = dest / 'fonts/comic-neue'; fonts.mkdir(parents=True)
    for name in list(FACES.values()) + ['OFL.txt']: shutil.copyfile(font_dir / name, fonts / name)
    up = base.FONT_UPSTREAM
    base.write(fonts / 'PROVENANCE.json', {'family': 'Comic Neue', 'release': TTFont(fonts / FACES['Regular'])['name'].getDebugName(5), 'license': 'OFL-1.1',
        'fonts': [{'filename': f, 'style': s, 'sha256': base.sha(fonts / f), 'source_url': up + f} for s, f in FACES.items()], 'license_source_url': up + 'OFL.txt'})
    (dest / 'art').mkdir(); base.art(dest / 'art/PAGE_001_ART.png')
    base.write(dest / 'lettering/LETTERING_STYLE.json', {'schema': 'SANDWICH_LETTERING_STYLE/v0.1', 'recommended_text_size': {'value_pt': 9.0}, 'recommended_padding_pt': 3.8})
    style = {'path': 'lettering/LETTERING_STYLE.json', 'sha256': base.sha(dest / 'lettering/LETTERING_STYLE.json')}
    font = {'path': 'fonts/comic-neue/' + FACES['Regular'], 'sha256': base.sha(fonts / FACES['Regular'])}
    base.write(dest / 'sandwich-project.json', {'schema': 'SANDWICH_STUDIO_PROJECT/v0.1-EXPERIMENT', 'project_id': 'DEMO_CONNECTED_001', 'title': 'Synthetic connected-balloon demo',
        'lettering': {'style': style, 'font': font}, 'pages': {'PAGE_001': {'workspace': 'pages/PAGE_001'}}})
    corpus = ''.join(t for _, t, *_ in LINES); cmap = TTFont(fonts / FACES['Regular']).getBestCmap(); assert all(ord(c) in cmap for c in corpus)
    base.write(dest / 'fonts/FONT_TEST_QUALIFICATION.json', [{'font_sha256': font['sha256'], 'status': 'QUALIFIED_FOR_TEST_USE', 'scope': 'GLYPH_COVERAGE_OF_PROJECT_DIALOGUE_ONLY',
        'corpus_sha256': hashlib.sha256(corpus.encode()).hexdigest().upper()}])
    page = dest / 'pages/PAGE_001'
    base.write(page / 'DIALOGUE_BINDING.json', {'schema': 'SANDWICH_DIALOGUE_BINDING/v0.1', 'page': 'PAGE_001',
        'entries': [{'entry_id': i, 'panel': 1, 'reading_order': n + 1, 'speaker': 'Character A', 'text': t} for n, (i, t, *_) in enumerate(LINES)]})
    base.write(page / 'FONT_SOURCE_BINDING.json', {'scope': 'PROJECT_TEST_FONTS', 'qualified_regular_evidence': 'fonts/FONT_TEST_QUALIFICATION.json',
        'manifests': [{'path': 'fonts/comic-neue/PROVENANCE.json', 'sha256': base.sha(fonts / 'PROVENANCE.json')}]})
    P1 = base.P1; PX = base.PX_TO_PT
    head_px = [P1[0] + 600 - 60, P1[1] + 240 - 60, 120, 120]; face_px = [P1[0] + 600 - 40, P1[1] + 240 - 30, 80, 70]
    reg = {'schema': 'SANDWICH_PAGE_REGISTRATION/v0.1', 'status': 'SYNTHETIC_FIXTURE', 'currentness': 'FIXTURE', 'source': {'path': 'art/PAGE_001_ART.png', 'sha256': base.sha(dest / 'art/PAGE_001_ART.png')},
           'source_dimensions': list(base.ART_SIZE), 'art_rect_bleed_pt': base.ART_RECT,
           'source_to_trim_pt': {'mode': 'UNIFORM_CONTAIN_NO_STRETCH', 'scale': [PX, PX], 'translation': base.ART_RECT[:2], 'crop': None, 'aspect_correction': 1},
           'production': {'trim_pt': [477, 738], 'bleed_pt': [9, 9], 'dpi': 400},
           'panels': {f'P{i}': {'source_bounds': b, 'dimensions_pt': [b[2] * PX, b[3] * PX], 'origin_bleed_pt': [base.ART_RECT[0] + b[0] * PX, base.ART_RECT[1] + b[1] * PX]} for i, b in ((1, P1), (2, base.P2))}}
    balloons = []
    for n, (i, t, spans, origin, width, tip) in enumerate(LINES):
        balloons.append({'id': i, 'panel': 'P1', 'speaker': 'Character A', 'text': t, 'order': n + 1, 'target_id': 'P1_CHARACTER_A_HEAD', 'origin_micropt': origin, 'width_micropt': width,
                         'tail_tip_micropt': tip, 'body_scale_ppm': 1000000, 'locks': {'position': False, 'width': False, 'tail_tip': False, 'tail_attachment': False, 'body_scale': False},
                         'protected_properties': [], 'provenance': {'position': 'FIXTURE', 'width': 'FIXTURE', 'tail_tip': 'FIXTURE' if tip else 'AUTO', 'dialogue': 'FIXTURE', 'auto_eligible': True},
                         'expressive': {'balloon_style': 'NORMAL', 'spans': spans, 'text_sha256': hashlib.sha256(t.encode()).hexdigest().upper()}})
    state = {'schema': 'HUMAN_EXPRESSIVE_LETTERING_PLAN/v0.1-RESEARCH', 'page': 'PAGE_001', 'status': 'TEST_ONLY', 'registration': reg, 'registration_hash': base.digest(reg),
             'style': style, 'font': font, 'font_pt': 9.0, 'padding_pt': 3.8, 'expressive_overrides': {'font_family': {}, 'font_size_micropt': {}},
             'regions': [{'id': 'P1_CHARACTER_A_HEAD', 'panel': 'P1', 'kind': 'SPEAKER_TARGET', 'bbox_pt': base.pt_box(head_px), 'authority': 'SYNTHETIC_FIXTURE'},
                         {'id': 'P1_CHARACTER_A_FACE', 'panel': 'P1', 'kind': 'CRITICAL_PROTECTED_FEATURE', 'bbox_pt': base.pt_box(face_px), 'authority': 'SYNTHETIC_FIXTURE'}],
             'bubble_connections': {}, 'balloons': balloons}
    base.write(page / 'INITIAL_STATE.json', state)
    print('synthetic connected project written:', dest)


if __name__ == '__main__':
    main(*sys.argv[1:3])
