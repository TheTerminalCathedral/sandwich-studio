"""Product-owned technical qualification of Bold / Italic / Bold Italic faces for one project page.

The per-text checks are those of the original editor's bold qualification, run here with this
product's own shaping code. Deliberate differences from the original: there is no allow-list of one
pre-approved face and no parent receipt chain; every Bold / Italic / Bold Italic face the project
provides is tested, at the project's text size, over the page's DIALOGUE_BINDING corpus plus the entries of an authorized dialogue extension its initial state appoints. Checks: for every dialogue line of the page, each face must shape the whole line
deterministically (twice, identical digest), produce finite ink bounds and real outlines, use only that
exact face, contain no missing glyph (gid 0), and a codepoint the face lacks must fail with
FONT_MISSING_GLYPH. The receipt is bound to the exact face file, its licence and provenance files, and
the SHA-256 of this product's expressive.py / engine.py / this script. Any change to those makes the
receipt stale and the face unavailable again (STALE_FACE_QUALIFICATION*). Nothing is copied from, or
trusted in, any earlier receipt. This is a technical test qualification, not a typographic appointment.

Usage: python -m sandwich_lettering.qualify_faces --project <root> [--page <id>] [--replace]
"""
import argparse, json, math, os, sys, time
from pathlib import Path

RECEIPT = 'BOLD_FACE_QUALIFICATION.json'   # file name read by expressive.bind (covers every non-Regular face)
STYLES = ('BOLD', 'ITALIC', 'BOLD_ITALIC')


def main(argv=None):
    ap = argparse.ArgumentParser(prog='sandwich_lettering.qualify_faces')
    ap.add_argument('--project', required=True); ap.add_argument('--page'); ap.add_argument('--replace', action='store_true')
    a = ap.parse_args(argv)
    from . import project as pc
    root = pc.resolve_root(a.project); proj = pc.load(root); page = a.page or next(iter(proj.pages)); here = proj.page_dir(page)
    old = here / RECEIPT
    if old.exists():
        if not a.replace: print('qualify_faces: a receipt exists; pass --replace to supersede it', file=sys.stderr); return 2
        old.rename(here / f'BOLD_FACE_QUALIFICATION.superseded-{time.strftime("%Y%m%dT%H%M%S")}.json')
    from . import engine as e
    e.load(root, page, 0); x = e.xp
    from . import dialogue_extensions
    corpus = dialogue_extensions.corpus(e.ROOT, here)  # script + appointed authorized extension entries
    faces = {}; report = []
    for family_id, family in x.CATALOG.items():
        for style in STYLES:
            r = family['faces'].get(style)
            if not r: report.append({'family': family['family'], 'style': style, 'status': 'FACE_NOT_PROVIDED'}); continue
            checks = []; status = 'QUALIFIED_FOR_TEST_USE'; reason = None
            try:
                for t in corpus:
                    spans = [{'start': 0, 'end': len(t), 'style': style}]
                    one = x.shape_line(t, spans, 0, len(t), family_id, e.SIZE, True); two = x.shape_line(t, spans, 0, len(t), family_id, e.SIZE, True)
                    assert e.digest(one) == e.digest(two), 'NONDETERMINISTIC_SHAPING'
                    assert all(math.isfinite(v) for v in one['ink_pt']), 'NONFINITE_INK'
                    assert any(g['path'] for run in one['runs'] for g in run['glyphs']), 'NO_OUTLINES'
                    assert all(run['face_sha256'] == r['sha256'] and all(g['gid'] != 0 for g in run['glyphs']) for run in one['runs']), 'WRONG_FACE_OR_MISSING_GLYPH'
                    checks.append({'text_sha256': x.text_hash(t), 'shape_sha256': e.digest(one)})
                try: x.shape_line('\U0010ffff', [{'start': 0, 'end': 1, 'style': style}], 0, 1, family_id, e.SIZE, True)
                except ValueError as ex: assert str(ex) == 'FONT_MISSING_GLYPH', 'MISSING_GLYPH_WRONG_ERROR'
                else: raise AssertionError('MISSING_GLYPH_MUST_FAIL')
            except (AssertionError, ValueError) as ex:
                status = 'QUALIFICATION_FAILED'; reason = str(ex)
            rec = {'status': status, 'family': family['family'], 'style': style, 'face_sha256': r['sha256'], 'provenance_sha256': r['provenance_sha256'], 'license_sha256': r['license_sha256'],
                   'engine_sha256': e.sha(x.__file__), 'geometry_engine_sha256': e.sha(e.__file__), 'qualification_script_sha256': e.sha(__file__),
                   'corpus_sha256': e.digest(corpus), 'corpus_size': len(corpus), 'checks': checks, 'failure': reason,
                   'scope': 'Technical test qualification of this exact face for this page dialogue corpus and this product code; not a typographic appointment.'}
            if status == 'QUALIFIED_FOR_TEST_USE': faces[r['sha256']] = rec
            report.append({k: rec[k] for k in ('family', 'style', 'status', 'failure', 'corpus_size')})
    receipt = {'schema': 'SANDWICH_FACE_QUALIFICATION/v1', 'product': 'sandwich_lettering', 'page': page, 'faces': faces, 'report': report}
    (here / RECEIPT).write_bytes(e.canonical(receipt))
    for line in report: print(json.dumps(line))
    return 0


if __name__ == '__main__':
    sys.exit(main())
