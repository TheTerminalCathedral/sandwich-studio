"""One lettering operation for an agent while no editor is open on the page: the same engine, commands, validation and
commit as the editor, under the same page lock. The request is one JSON object on standard input; the answer is one
JSON object on standard output. Edits need the words of the HUMAN instruction the agent acts on; they are recorded as
the agent's claim, never as a HUMAN action."""
import argparse, json, sys
from .english import said, request_body


def brief(p):
    """What an agent needs from a full editor payload."""
    s, sc = p['state'], p['scene']; items = {i['id']: i for i in sc['items']}; typo = {t['id']: t for t in sc.get('typography') or []}
    def mid(b): return [[round(b['origin_micropt'][k] / 1e6 + (seg[0][k] + 3 * seg[1][k] + 3 * seg[2][k] + seg[3][k]) / 8, 1) for k in (0, 1)] for seg in items[b['id']].get('body_segments') or []]
    return {'head': {k: p['head'][k] for k in ('hash', 'revision')}, 'can_undo': bool(p['head']['undo']), 'can_redo': bool(p['head']['redo']),
            'hard_findings': sc['hard_findings'], 'warnings': sc['warnings'],
            'findings': [{'level': f['level'], 'code': f['code'], 'objects': f.get('objects') or [], **{k: f[k] for k in ('finding_id', 'review') if k in f}} for f in sc['findings']], 'review': sc.get('review'),
            'panels': {k: {'size_pt': v['dimensions_pt'], 'origin_pt': v['origin_bleed_pt']} for k, v in s['registration']['panels'].items()},
            'faces': {fid: {'family': f['family'], 'styles': sorted(k for k, r in f['faces'].items() if r.get('qualification') == 'QUALIFIED_FOR_TEST_USE')} for fid, f in p['catalog'].items()},
            'layer_order': (sc.get('bubble_features') or {}).get('order'), 'connections': (sc.get('bubble_features') or {}).get('connections'),
            'balloons': [{'id': b['id'], 'panel': b['panel'], 'speaker': b['speaker'], 'text': b['text'], 'origin_pt': [v / 1e6 for v in b['origin_micropt']], 'width_pt': b['width_micropt'] / 1e6,
                          'body_scale_percent': b.get('body_scale_ppm', 1000000) / 10000, 'tail_tip_pt': None if b.get('tail_tip_micropt') is None else [v / 1e6 for v in b['tail_tip_micropt']],
                          'tail_attachment_segment': b.get('tail_attachment_segment'), 'body_segment_midpoints_pt': mid(b), 'tail_tip_now_pt': [round(v, 2) for v in (items[b['id']].get('tail') or {}).get('tip') or []], 'tail_starts_pt': [round(v, 2) for v in ((items[b['id']].get('tail') or {}).get('route') or [[]])[0]],
                          'speaker_target_bbox_pt': next((r['bbox_pt'] for r in s['regions'] if r['id'] == b['target_id']), None), 'font_size_pt': (typo.get(b['id'], {}).get('font_size_micropt') or [0])[0] / 1e6 or None, 'font_family': (typo.get(b['id'], {}).get('font_family') or [None])[0], 'bbox_pt': items[b['id']].get('bbox_pt'),
                          'locks': b['locks'], 'human_protected': b.get('protected_properties', []), 'text_spans': b['expressive']['spans'], 'balloon_style': b['expressive']['balloon_style']} for b in s['balloons']]}


def answer(q, out):
    if q['operation'] in ('EXPORT', 'PREVIEW_BATCH_EDIT', 'REFLOW_OPTIONS'): return out
    if q['operation'] == 'PREVIEW_COMPACT_BALLOON':
        r = {k: v for k, v in out.items() if k not in ('scene', 'state')}; sc = out.get('scene') or (out.get('proposal') or {}).get('scene')
        if sc and sc.get('svg'):
            from . import server as sv
            r['preview_image'] = sv.agent_preview(sc['svg'])
        if isinstance(r.get('proposal'), dict): r['proposal'] = {k: v for k, v in r['proposal'].items() if k not in ('compact_layout', 'scene', 'state')}
        return r
    return brief(out)


def main(argv=None):
    ap = argparse.ArgumentParser(prog='sandwich-lettering-agent-op'); ap.add_argument('--project', required=True); ap.add_argument('--page', required=True); ap.add_argument('--node', default=None); a = ap.parse_args(argv)
    try:
        from . import server as sv, draft_store, export_store
        root = sv.project_config.resolve_root(a.project); here = sv.project_config.load(root).page_dir(a.page)
        if any(q.is_symlink() or (hasattr(q, 'is_junction') and q.is_junction()) for q in (here, here / 'draft')): raise ValueError('LINK_REFUSED: page draft folder')
        q = request_body(sys.stdin.buffer.read(65536)); sv.project_config.bound(root, json.loads((root / 'sandwich-project.json').read_text(encoding='utf-8'))['project_id'], q.pop('binding', None))  # an inner part of the Studio: before anything is locked or written
        with draft_store.PageLock(here):
            draft_store.recover(here / 'draft'); export_store.recover(here / 'exports'); sv.bind(root, a.page, 0, a.node)
            out = answer(q, sv.command(sv.agent_request(q), 'AGENT_INSTRUCTED'))
        sys.stdout.buffer.write(json.dumps(out).encode('utf-8') + b'\n'); return 0
    except Exception as ex:
        print(f'lettering: {said(ex)}', file=sys.stderr); return 2


if __name__ == '__main__': sys.exit(main())
