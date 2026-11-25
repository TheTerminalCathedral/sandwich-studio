"""One explicit joint shape/width/height/wrap proposal and canonical apply path."""
import copy
import sys
from collections import Counter

VERSION = 'COMPACT_BALLOON_PROPOSAL/v0.1'


def finding_key(f):
    return (f['code'], tuple(sorted(f.get('objects', []))), repr(f.get('detail')))


def burden(scene):
    counts = Counter()
    areas = Counter()
    for f in scene['findings']:
        if f['level'] != 'HARD_INVALID' and f['code'] != 'READING_ORDER_RISK':
            continue
        k = finding_key(f)
        counts[k] += 1
        witness = f.get('witness_pt')
        if isinstance(witness, list) and len(witness) == 4:
            areas[k] += max(0, witness[2]) * max(0, witness[3])
    return counts, areas


def no_worse(before, after):
    bc, ba = burden(before)
    ac, aa = burden(after)
    return all(n <= bc[k] for k, n in ac.items()) and all(n <= ba[k] + .01 for k, n in aa.items())


def selected(state, q, x):
    b = next(b for b in state['balloons'] if b['id'] == q['balloon_id'])
    if q.get('dialogue_hash') != x.text_hash(b['text']):
        raise ValueError('TEXT_STYLE_SPAN_STALE')
    if b.get('locks', {}).get('width') or b.get('locks', {}).get('full'):
        raise ValueError('COMPONENT_LOCKED')
    return b


def preview(state, q, e, x, scene_for):
    b = selected(state, q, x)
    from . import compact_layout  # Phase 2C: package-relative import (only change)
    try:
        return compact_layout.preview(state,q,e,x,scene_for,sys.modules[__name__])
    except e.wrap_search.CompactSearchLimit:
        return {'status':'NO_IMPROVEMENT','reason':'COMPACT_SEARCH_BUDGET_REACHED','message':'The search reached its calculation limit. Your draft is unchanged; try again or adjust the width slightly.'}


def apply(state, q, e, x, scene_for, origin):
    if origin != 'HUMAN_UI':
        raise ValueError('HUMAN_COMPACT_APPLY_REQUIRED')
    b = selected(state, q, x)
    result = preview(state, q, e, x, scene_for)
    if result['status'] != 'PROPOSAL' or q.get('proposal_hash') != result['proposal_hash']:
        raise ValueError('COMPACT_PROPOSAL_STALE')
    previous = b['width_micropt']
    b['width_micropt'] = result['proposal']['width_micropt']
    if result['proposal'].get('compact_layout'):
        b['compact_layout']=copy.deepcopy(result['proposal']['compact_layout'])
        b['body_scale_ppm']=result['proposal']['body_scale_ppm']
        b.pop('compact_envelope',None)
        b['protected_properties']=sorted(set(b.get('protected_properties',[])+['body_scale']))
    if result['proposal'].get('compact_envelope'):
        b['compact_envelope']=copy.deepcopy(result['proposal']['compact_envelope'])
        b['protected_properties']=sorted(set(b.get('protected_properties',[])+['body_scale']))
    b['protected_properties'] = sorted(set(b.get('protected_properties', []) + ['width']))
    return {'actor': 'HUMAN', 'operation': 'APPLY_COMPACT_BALLOON', 'balloon': b['id'],
            'before_width_micropt': previous, 'proposal_hash': result['proposal_hash'],
            'proposal': result['proposal'], 'font_text_style_padding_position_tail_refs_preserved': True}
