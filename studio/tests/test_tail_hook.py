"""Issue #68: speech balloon tails must not curl into a hook at the tip (synthetic geometry only)."""
import ast, hashlib, math, sys, unittest
from types import SimpleNamespace
from support import PRODUCT
sys.path.insert(0, str(PRODUCT))
from sandwich_lettering import engine as E


def ellipse_body(cx, cy, w, h):
    points = [[cx + x * w * .46, cy + y * h * .46] for x, y in E.base.KNOTS]
    return points, E.base.bodysegments(points)


def hook(tail, tip, anchor, body):
    """Worst hook measures over the centre curve and both outline edges, each sampled towards the tip.

    Returns (backtrack, overshoot, progress): backtrack is the largest distance a curve moves back away from the tip
    after having been closer (relative to the curve length); overshoot is how far a curve passes beyond the tip along
    the approach direction (start->tip, relative to the tail span); progress is the smallest cosine between a curve step
    and the approach direction (negative means the curve turns back)."""
    segs = body[1]; idx = min(range(len(segs)), key=lambda i: math.dist(E.base.cubic(*segs[i], .5), tip)); start = E.base.cubic(*segs[idx], .5)
    span = math.dist(start, tip); v = [(tip[k] - start[k]) / span for k in (0, 1)]
    _, route, poly, _ = tail({'tip': tip, 'anchor': anchor}, *body)
    back = over = 0; progress = 1
    for line in (route, poly[:65], poly[65:][::-1]):
        d = [math.dist(p, tip) for p in line]; length = sum(math.dist(p, q) for p, q in zip(line, line[1:])); nearest = d[0]
        for x in d: nearest = min(nearest, x); back = max(back, (x - nearest) / length)
        for p, q in zip(line, line[1:]):
            n = math.dist(p, q)
            if n > 1e-12: progress = min(progress, ((q[0] - p[0]) * v[0] + (q[1] - p[1]) * v[1]) / n)
            over = max(over, ((q[0] - tip[0]) * v[0] + (q[1] - tip[1]) * v[1]) / span)
    return back, over, progress


def base_width(tip, body):
    segs = body[1]; idx = min(range(len(segs)), key=lambda i: math.dist(E.base.cubic(*segs[i], .5), tip))
    return math.dist(E.base.cubic(*segs[idx], .5), tip), math.dist(E.base.cubic(*segs[idx], .19), E.base.cubic(*segs[idx], .81))


def adapter_tail():
    """The segment-count adapter of expressive.py, compiled the same way, from the current tail_b3 definition."""
    tree = ast.parse((E.INHERITED / 'tail_b3.py').read_text(encoding='utf-8-sig'))
    node = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == 'tail')
    target = 'idx = min(range(len(segs)), key=lambda i: math.dist(base.cubic(*segs[i], 0.5), tip))'
    code = ast.unparse(node).replace('range(16)', 'range(len(segs))')
    assert target in code, 'expressive.py adapter replacement target missing'
    code = code.replace(target, 'idx = e.get("attachment_segment_index"); idx = min(range(len(segs)), key=lambda i: math.dist(base.cubic(*segs[i], 0.5), tip)) if idx is None else idx')
    ns = {'base': E.base, 'old': SimpleNamespace(split=E.split), 'math': math}; exec(compile(code, 'B3_segment_count_adapter', 'exec'), ns)
    return ns['tail']


class TailHook(unittest.TestCase):
    def assertNoHook(self, measures, witness):
        back, over, progress = measures
        self.assertLess(back, 1e-9, witness); self.assertLess(over, 1e-9, witness); self.assertGreater(progress, .5, witness)

    def test_reported_diagonal_offset_has_no_hook(self):
        # balloon up-left of the speaker, tip lower-right, anchor offset back and sideways from the tip; the inherited
        # definition aimed the final tangent at the anchor and the centre curve passed the tip and turned back (progress -0.18)
        body = ellipse_body(100, 100, 80, 50)
        self.assertNoHook(hook(E.tail_geometry, [150, 140], [128, 150], body), 'reported')

    def test_sweep_diagonal_and_offset_configurations(self):
        # Tails at least as long as their attachment width. Stubbier tails (tip almost touching the body) have a separate,
        # anchor-independent outline artefact that also occurs with a straight-on anchor; it is not covered here.
        tails = (E.tail_geometry, adapter_tail()); checked = 0
        for W, H in ((80, 50), (40, 40), (160, 60), (60, 110), (200, 40)):
            body = ellipse_body(100, 100, W, H)
            for deg in range(0, 360, 15):
                for r in (1.1, 1.2, 1.5, 2.5, 4, 6):
                    tip = [100 + r * W * .46 * math.cos(math.radians(deg)), 100 + r * H * .46 * math.sin(math.radians(deg))]
                    span, width = base_width(tip, body)
                    if span < width: continue
                    for adeg in range(0, 360, 30):
                        for ad in (.5, 40, 200):
                            anchor = [tip[0] + ad * math.cos(math.radians(adeg)), tip[1] + ad * math.sin(math.radians(adeg))]
                            for tail in tails:
                                self.assertNoHook(hook(tail, tip, anchor, body), (W, H, deg, r, adeg, ad)); checked += 1
        self.assertGreater(checked, 10000)

    def test_deterministic(self):
        body = ellipse_body(100, 100, 80, 50)
        self.assertEqual(E.tail_geometry({'tip': [150, 140], 'anchor': [128, 150]}, *body), E.tail_geometry({'tip': [150, 140], 'anchor': [128, 150]}, *body))

    def test_smooth_tails_unchanged(self):
        # captured from the inherited definition before the issue #68 amendment
        expected = (([100, 150], [100, 190], 'dad68a23c632f804da3600aa484c623d94c137ecab262752daab34d222ae75c8', 28.237543764126737),
                    ([100, 140], [100, 141], '3061887a77543cd6768b890796b3a52677972eeaa04f33b876e3c44f76acec92', 18.799633596412583),
                    ([150, 140], [170, 170], '1908f7e9f129346ef8dfa43f6dd22977be34634077b510f2966e9129078bf598', 32.7158255849239),
                    ([60, 60], [40, 40], '6509b5c2cb04e0184db95bbf60bfcc851f5ed685eb31d36ba5c6f2582a47fdc2', 28.65118173072268))
        body = ellipse_body(100, 100, 80, 50)
        for tail in (E.tail_geometry, adapter_tail()):
            for tip, anchor, path_sha, length in expected:
                path, _, _, got = tail({'tip': tip, 'anchor': anchor}, *body)
                self.assertEqual(hashlib.sha256(path.encode()).hexdigest(), path_sha, tip)
                self.assertAlmostEqual(got, length, places=9)


if __name__ == '__main__':
    unittest.main()
