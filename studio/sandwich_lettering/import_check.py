"""The editor's own validation of one page's initial state, without opening an editor or writing anything (WP09).

Binds the engine to the given project page exactly as the lettering service does (including its Node.js, which connected
balloons need), then computes the scene of
INITIAL_STATE.json through the same `scene_for` (engine checks, expressive checks, panel-border layer, artwork successor
and dialogue extension). Prints one JSON object: the state hash, the SHA-256 of the lettering SVG and of the canonical
scene without its `timings_ms` (how long the layout took), and the finding counts. A validation error exits with code 2 and its code on standard error.

Usage: python -m sandwich_lettering.import_check --project <root> --page <id> [--node <Node.js executable>]
"""
import argparse, hashlib, json, subprocess, sys

VOLATILE = ('timings_ms',)  # how long the layout took; everything else in a scene is a pure function of the state and the program


def main(argv=None):
    ap = argparse.ArgumentParser(prog='sandwich_lettering.import_check'); ap.add_argument('--project', required=True); ap.add_argument('--page', required=True); ap.add_argument('--node', default=None)
    a = ap.parse_args(argv)
    try:
        from . import project as pc, engine as e, server as sv
        from .english import said
        root = pc.resolve_root(a.project); here = pc.load(root).page_dir(a.page)
        e.load(root, a.page, 0)
        e.bubble_features.NODE = sv.find_node(a.node)  # as the editor binds itself (server.bind): the Studio's Node.js, which draws connected balloons
        s = e.read(here / 'INITIAL_STATE.json'); sc = sv.scene_for(s)
        out = {'page': a.page, 'state_hash': e.digest(s), 'svg_sha256': hashlib.sha256(sc['svg'].encode('utf-8')).hexdigest().upper(),
               'scene_sha256': hashlib.sha256(e.canonical({k: v for k, v in sc.items() if k not in VOLATILE})).hexdigest().upper(), 'hard_findings': sc['hard_findings'], 'warnings': sc['warnings'],
               'finding_codes': sorted({f['code'] for f in sc['findings']})}
        sys.stdout.write(json.dumps(out) + '\n'); return 0
    except subprocess.TimeoutExpired:
        print('import check: CONNECTION_DRAWING_TIMED_OUT: drawing the connected balloons took too long', file=sys.stderr); return 2
    except subprocess.CalledProcessError:
        print('import check: CONNECTION_DRAWING_FAILED: Node.js could not draw the connected balloons', file=sys.stderr); return 2
    except Exception as ex:
        try: from .english import said; why = said(ex)
        except Exception: why = type(ex).__name__
        print(f'import check: {why or type(ex).__name__}', file=sys.stderr); return 2


if __name__ == '__main__': sys.exit(main())
