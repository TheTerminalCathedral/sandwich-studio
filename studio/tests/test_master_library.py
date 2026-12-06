"""WP04 (P1): the master library (docs/MASTERS.md). Synthetic data only. Groups, locations and props; their references
in image work orders; the HUMAN's rulings on reference files (approve, select, reject, style) through the decision
flow; continuity crops of earlier pages with their provenance."""
import json, shutil, tempfile, unittest
from pathlib import Path
from PIL import Image
from test_agent_parity import agent, cli, picture
from sandwich_studio import workspace as ws, decisions, approvals

P = 'PAGE_001'


class MasterLibrary(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix='library ')); self.proj = self.tmp / 'My Comic'; cli('init', '--demo', '--project', self.proj)
        self.chars = [m['id'] for m in agent(self.proj, 'masters.list')['masters'] if m['kind'] == 'CHARACTER'][:2]

    def tearDown(self): shutil.rmtree(self.tmp, ignore_errors=True)

    def entity(self, eid): return next(m for m in agent(self.proj, 'masters.list')['masters'] if m['id'] == eid)

    def file(self, name, color):
        f = self.tmp / name; f.write_bytes(picture(size=(240, 240), color=color)); return f

    def rule(self, eid, sha, role, ruling, reason=''):
        """The agent asks; SIMULATED HUMAN: the answer under Decisions, after the Studio's window."""
        r = agent(self.proj, 'decision.request', kind='REFERENCE_RULING', entity=eid, sha256=sha, role=role, ruling=ruling, **({'reason': reason} if reason else {}))
        w = ws.Workspace(self.proj); D = decisions.Decisions(w, approvals.Approvals(w)); q = D.show(r['id'])['request']
        D.answer({'id': r['id'], 'request_sha256': q['request_sha256'], 'answer': 'CONFIRM', 'looked': True}); return r['id']

    def test_groups_locations_and_props_reach_the_work_order_with_their_roles(self):
        agent(self.proj, 'master.add', id='HARBOUR', kind='LOCATION', name='The harbour', description='Stone quay, two cranes.')
        agent(self.proj, 'reference.add', character='HARBOUR', file=self.file('harbour.png', (30, 90, 140)), role='LOCATION', label='quay at dusk')
        agent(self.proj, 'master.add', id='CREW', kind='GROUP', name='The crew', members=','.join(self.chars))
        self.assertIn('GROUP_MEMBERS_INVALID', agent(self.proj, 'master.add', ok=False, id='GANG', kind='GROUP', name='x', members='NOBODY'))
        self.assertIn('MASTER_EXISTS', agent(self.proj, 'master.add', ok=False, id='HARBOUR', kind='PROP', name='x'))
        self.assertEqual((self.entity('CREW')['kind'], self.entity('CREW')['members']), ('GROUP', self.chars))
        for c in self.chars: agent(self.proj, 'reference.add', character=c, file=self.file(c + '.png', (200, 10, 10)), role='IDENTITY')
        o = agent(self.proj, 'workorder.prepare', operation='PAGE_REWORK', page=P, note='the quay behind them', cast='CREW,HARBOUR')['order']
        roles = [i['role'] for i in o['inputs'] if i['role'].startswith('IMAGE')]
        self.assertTrue(any('identity of ' + self.chars[0] in r for r in roles) and any('identity of ' + self.chars[1] in r for r in roles), 'a group stands for its members')
        self.assertIn('location HARBOUR: what this place looks like; not a character', ' | '.join(roles)); self.assertLess(max(k for k, r in enumerate(roles) if 'identity of' in r), next(k for k, r in enumerate(roles) if 'location HARBOUR' in r), 'locations after the identities')
        self.assertIn('REFERENCE_NOT_APPROVED: HARBOUR', ' '.join(o['references']['warnings']))

    def test_only_the_human_rules_and_a_rejected_file_is_never_given(self):
        c = self.chars[0]; a = agent(self.proj, 'reference.add', character=c, file=self.file('a.png', (10, 200, 10)), role='IDENTITY')['asset']; b = agent(self.proj, 'reference.add', character=c, file=self.file('b.png', (10, 10, 200)), role='IDENTITY')['asset']
        self.assertNotIn('master.rule', json.dumps(agent(self.proj, 'decision.kinds')), 'an agent can only ask'); self.assertNotIn('rulings', json.dumps([x for x in self.entity(c)['assets'] if x['sha256'] == a['sha256']]))
        self.rule(c, a['sha256'], 'IDENTITY', 'SELECT', 'the one with the scarf')
        fa = next(x for x in self.entity(c)['assets'] if x['sha256'] == a['sha256']); self.assertEqual((fa['effective_status'], fa['slot_current'], fa['ruling']['by']), ('SELECTED', True, 'HUMAN_DECISION'))
        o = agent(self.proj, 'workorder.prepare', operation='PAGE_REWORK', page=P, note='x', cast=c)['order']; paths = [i['path'] for i in o['inputs']]
        self.assertIn(a['path'], paths); self.assertNotIn(b['path'], paths, 'the selected identity is given, not the other candidate'); self.assertFalse([x for x in o['references']['warnings'] if x.startswith('IDENTITY_NOT_APPROVED: ' + c)])
        self.rule(c, a['sha256'], 'IDENTITY', 'REJECT', 'wrong nose')
        o = agent(self.proj, 'workorder.prepare', operation='PAGE_REWORK', page=P, note='x', cast=c)['order']; self.assertNotIn(a['path'], [i['path'] for i in o['inputs']], 'a rejected file is never given')
        self.rule(c, b['sha256'], 'IDENTITY', 'STYLE_INCOMPATIBLE'); fb = next(x for x in self.entity(c)['assets'] if x['sha256'] == b['sha256']); self.assertEqual(fb['style_ruling'], 'STYLE_INCOMPATIBLE')
        self.assertIn('RULING_ALREADY_IN_FORCE', agent(self.proj, 'decision.request', ok=False, kind='REFERENCE_RULING', entity=c, sha256=a['sha256'], role='IDENTITY', ruling='REJECT'))
        first = agent(self.proj, 'decision.request', kind='REFERENCE_RULING', entity=c, sha256=b['sha256'], role='IDENTITY', ruling='APPROVE')['id']
        self.rule(c, a['sha256'], 'IDENTITY', 'SELECT'); self.assertEqual(agent(self.proj, 'decision.show', id=first)['state'], 'STALE', 'a ruling asked before another was recorded is asked again')
        (self.proj / 'sources/masters/rulings/0002.json').write_text('{}', encoding='utf-8'); self.assertIn('RULINGS_DAMAGED', agent(self.proj, 'masters.list', ok=False), 'a damaged chain refuses')

    def test_a_ruling_or_numbering_written_by_hand_is_no_human_decision(self):
        c = self.chars[0]; f = agent(self.proj, 'reference.add', character=c, file=self.file('a.png', (10, 200, 10)), role='IDENTITY')['asset']
        d = self.proj / 'sources/masters/rulings'; d.mkdir(parents=True)
        forged = {'schema': 'SANDWICH_REFERENCE_RULING/v1', 'n': 1, 'previous': None, 'entity': c, 'sha256': f['sha256'], 'role': 'IDENTITY', 'path': f['path'], 'ruling': 'APPROVE', 'note': '',
                  'decided': {'by': 'HUMAN', 'channel': 'HUMAN_LOCAL_BROWSER_SESSION', 'decision_request': 'DR-9999-DEADBEEF'}}
        (d / '0001.json').write_text(json.dumps(forged), encoding='utf-8'); self.assertIn('RULINGS_DAMAGED', agent(self.proj, 'masters.list', ok=False))
        (d / '0001.json').unlink(); e = self.proj / 'sources/numbering/epochs'; e.mkdir(parents=True)
        (e / '0001.json').write_text(json.dumps({'schema': 'SANDWICH_NUMBERING_EPOCH/v1', 'n': 1, 'previous': None, 'numbers': {'PAGE_001': 5}, 'changes': [{'page': 'PAGE_001', 'from': 1, 'to': 5}], 'proposal_sha256': 'X', 'decided': {'decision_request': 'DR-9999-DEADBEEF'}}), encoding='utf-8')
        self.assertIn('NUMBERING_DAMAGED', agent(self.proj, 'pages.numbering', ok=False))

    def test_a_member_keeps_its_look_whatever_the_order_of_the_cast(self):
        a, b = self.chars; agent(self.proj, 'master.add', id='CREW', kind='GROUP', name='The crew', members=f'{a},{b}')
        for c in (a, b): agent(self.proj, 'reference.add', character=c, file=self.file(c + '.png', (200, 10, 10)), role='IDENTITY')
        agent(self.proj, 'reference.add', character=a, file=self.file('coat.png', (9, 9, 9)), role='LOOK', label='Coat')
        for cast in (f'CREW,{a}/Coat', f'{a}/Coat,CREW'):
            o = agent(self.proj, 'workorder.prepare', operation='PAGE_REWORK', page=P, note='x', cast=cast)['order']; self.assertIn("LOOK 'Coat' of " + a, ' | '.join(i['role'] for i in o['inputs']), cast)

    def test_a_panel_of_an_earlier_page_becomes_a_continuity_reference_with_its_provenance(self):
        agent(self.proj, 'master.add', id='LAMP', kind='PROP', name='The lamp')
        r = agent(self.proj, 'reference.from_page', entity='LAMP', page=P, panel='P1')
        e = r['asset']; pv = e['provenance']; self.assertEqual((e['role'], e['status'], pv['page'], pv['panel'], pv['kind']), ('CONTINUITY', 'CANDIDATE', P, 'P1', 'CONTINUITY_CROP'))
        w = ws.Workspace(self.proj); self.assertEqual(pv['artwork']['sha256'], w.current_source(P)['sha256'])
        with Image.open(self.proj / e['path']) as im: self.assertEqual(list(im.size), pv['box'][2:])
        self.assertIn('PANEL_UNKNOWN', agent(self.proj, 'reference.from_page', ok=False, entity='LAMP', page=P, panel='P9'))


if __name__ == '__main__': unittest.main()
