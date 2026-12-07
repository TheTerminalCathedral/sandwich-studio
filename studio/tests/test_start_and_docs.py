"""First-start overview, offline guides, and documentation consistency: every referenced guide exists, every
documented `python -m sandwich_studio <command> <sub>` exists in the CLI, the method attribution and upstream link are
present, and no guide claims a verified real Codex run or a release."""
import json, re, shutil, subprocess, tempfile, unittest
from pathlib import Path
from support import PRODUCT, PY
from test_studio import Studio
from test_story_projects import cli, EXAMPLE
from sandwich_studio import story as st

UPSTREAM = 'https://github.com/TheTerminalCathedral/AI-Madpakken'
GUIDES = ['README.md', 'HUMAN-SANDWICH.md', 'INSTALL-HUMAN.md', 'INSTALL-CODEX.md', 'AGENTS.md', 'AGENT-ACTIONS.md', 'WORKFLOW.md', 'STORY-HANDOFF.md', 'PROJECTS.md',
          'OPERATIONS.md', 'UPGRADE.md', 'RELEASING.md', 'SECURITY.md', 'PRIVACY.md', 'THIRD_PARTY_NOTICES.md', 'LICENSE_POLICY.md', 'ATTRIBUTION.md']
APACHE_SHA256 = 'cfc7749b96f63bd31c3c42b5c471bf756814053e847c10f3eb003417bc523d30'  # official text, apache.org
CREDIT = 'Created by Dan Almer Jensen / TheTerminalCathedral.'
COPYRIGHT = 'Copyright © 2026 Dan Almer Jensen / TheTerminalCathedral'


class StartView(unittest.TestCase):
    def test_start_overview_follows_the_project_and_guides_are_served_offline(self):
        tmp = Path(tempfile.mkdtemp(prefix='start view ')); proj = tmp / 'p'; cli('init', '--project', proj, '--id', 'START_TEST', '--name', 'Start')
        cli('story', 'import', '--project', proj, '--package', EXAMPLE)
        s = Studio(proj).start()
        try:
            code, info = s.http.get('/api/start'); self.assertEqual(code, 200)
            steps = {x['step']: x for x in info['steps']}
            self.assertFalse(steps['Story source confirmed by you']['done']); self.assertEqual(steps['Story source confirmed by you']['pending_proposals'], 1)
            self.assertEqual(info['upstream']['url'], UPSTREAM); self.assertIn('not yet been verified', info['codex_status'])
            self.assertEqual(info['creator'], 'Dan Almer Jensen / TheTerminalCathedral')
            pid = st.Store(proj).proposals()[0]
            self.assertEqual(s.nav('/human/story', {'operation': 'CONFIRM_STORY_PROPOSAL', 'proposal_id': pid, 'base_version': None, 'acknowledge_consequences': True, 'confirmation': st.CONFIRM_PHRASE})[0], 200)  # TEST ACTION
            self.assertTrue({x['step']: x for x in s.http.get('/api/start')[1]['steps']}['Story source confirmed by you']['done'])
            for name in info['docs']:
                code, raw = s.http.req('GET', '/docs/' + name); self.assertEqual(code, 200, name); self.assertTrue(raw.startswith(b'#'), name)
            for bad in ('/docs/../sandwich-project.json', '/docs/%2e%2e/x', '/docs/requirements.txt', '/docs/'):
                self.assertEqual(s.http.req('GET', bad)[0], 404, bad)
            c = __import__('http.client').client.HTTPConnection('127.0.0.1', s.port); c.request('GET', '/docs/README.md', headers={'Host': f'127.0.0.1:{s.port}'}); r = c.getresponse(); r.read()
            self.assertTrue(r.getheader('Content-Type').startswith('text/plain')); self.assertIn('sandbox', r.getheader('Content-Security-Policy')); c.close()
        finally: s.kill()
        shutil.rmtree(tmp, ignore_errors=True)


class DocsConsistency(unittest.TestCase):
    def text(self, n): return (PRODUCT / n).read_text(encoding='utf-8')

    def test_every_referenced_guide_and_file_exists(self):
        for g in GUIDES:
            self.assertTrue((PRODUCT / g).is_file(), g)
            if g == 'THIRD_PARTY_NOTICES.md': continue  # names files of upstream third-party repositories, not of this product
            for ref in re.findall(r'`((?:docs/|scripts/|examples/)[A-Za-z0-9_.-]+(?:/[A-Za-z0-9_.-]+)*|[A-Z][A-Z0-9_-]+\.md|requirements\.txt|package(?:-lock)?\.json)`', self.text(g)):
                if '<' in ref or ref.startswith(('sandwich-project', 'story-handoff', 'WORK_ORDER', 'RESULT', 'CURRENT', 'MASTERS', 'IMPORTS', 'INITIAL_STATE', 'DIALOGUE_BINDING', 'SERVICE_SESSION', 'NOTES', 'PROVENANCE', 'OFL', 'LETTERING_STYLE', 'FONT_', 'BOLD_', 'PAGE_PLAN', 'SCENE', 'SANDWICH-STUDIO', 'CONFIRMATION', 'PROPOSAL', 'COPY_')): continue
                if ref.startswith('MADPAKKEN/'): continue
                cand = [PRODUCT / ref, PRODUCT / 'docs' / ref]
                self.assertTrue(any(c.exists() for c in cand), f'{g} references missing {ref}')

    def test_documented_commands_exist(self):
        out = subprocess.run([PY, '-m', 'sandwich_studio', '--help'], cwd=str(PRODUCT), capture_output=True, text=True).stdout
        seen = set()
        for g in GUIDES:
            for cmd, sub in re.findall(r'sandwich_studio ([a-z-]+)(?: ([a-z-]+))?', self.text(g)):
                seen.add((cmd, sub))
        self.assertTrue(seen)
        for cmd, sub in seen:
            if cmd in ('init', 'serve'): continue
            self.assertIn(cmd, out, cmd)
            if sub and not sub.startswith('-') and cmd in ('story', 'character', 'reference', 'art', 'page', 'work-order', 'upgrade'):
                r = subprocess.run([PY, '-m', 'sandwich_studio', cmd, '--help'], cwd=str(PRODUCT), capture_output=True, text=True).stdout
                self.assertIn(sub, r, f'{cmd} {sub}')

    def test_attribution_and_claims(self):
        for g in ('README.md', 'HUMAN-SANDWICH.md'):
            t = self.text(g); self.assertIn(UPSTREAM, t, g); self.assertIn('Dan Almer Jensen', t, g); self.assertIn('CC BY 4.0', t, g)
        self.assertIn('not endorsed', self.text('HUMAN-SANDWICH.md'))
        for g in ('README.md', 'HUMAN-SANDWICH.md', 'NOTICE', 'ATTRIBUTION.md'): self.assertIn(CREDIT, self.text(g), g)
        for g in ('NOTICE', 'ATTRIBUTION.md', 'LICENSE_POLICY.md'): self.assertIn(COPYRIGHT, self.text(g), g)
        self.assertEqual(json.loads(self.text('package.json'))['author'], 'Dan Almer Jensen / TheTerminalCathedral')
        self.assertIn('Section 5', self.text('HUMAN-SANDWICH.md'), 'CC BY 4.0 warranty-disclaimer reference')
        self.assertEqual(__import__('hashlib').sha256((PRODUCT / 'LICENSE').read_bytes()).hexdigest(), APACHE_SHA256, 'LICENSE must be the unmodified Apache-2.0 text')
        pkg = json.loads(self.text('package.json')); self.assertEqual(pkg['license'], 'Apache-2.0'); self.assertIs(pkg['private'], True)
        self.assertIn('this beta is published as a public GitHub pre-release', ' '.join(self.text('LICENSE_POLICY.md').replace('>', ' ').split()))
        readme = ' '.join(self.text('README.md').replace('>', ' ').split())
        for s in ('published as a public GitHub pre-release', 'Licence: Apache License 2.0'): self.assertIn(s, readme)
        for g in ('NOTICE', 'ATTRIBUTION.md'):
            t = ' '.join(self.text(g).split())
            for s in (UPSTREAM, 'https://creativecommons.org/licenses/by/4.0/', 'CC BY 4.0', 'Section 5', 'not endorsed', 'Copyright 2014 The Comic Neue Project Authors'): self.assertIn(s, t, (g, s))
        for ref in ('THIRD_PARTY_NOTICES.md', 'LICENSES/', 'ATTRIBUTION.md', 'HUMAN-SANDWICH.md'): self.assertIn(ref, self.text('NOTICE'))
        js = (PRODUCT / 'sandwich_studio' / 'web' / 'studio.js').read_text(encoding='utf-8')
        for s in ('Software licence: Apache License 2.0', 'This beta is published as a public pre-release.', "doc('ATTRIBUTION.md'"): self.assertIn(s, js, 'About screen')
        for p in [PRODUCT / g for g in GUIDES] + sorted((PRODUCT / 'docs').glob('*.md')):
            t = ' '.join(p.read_text(encoding='utf-8').lower().split())
            for stale in ('no licence has been chosen', 'licence is not yet decided', 'licence is not yet applied', 'software licence is not yet'):
                self.assertNotIn(stale, t, f'{p.name}: stale licence status')
        for g in GUIDES:
            t = self.text(g).lower()
            for claim in ('real codex run has been verified', 'publicly released', 'generally available', 'fully autonomous'):
                self.assertNotIn(claim, t, f'{g}: {claim}')


if __name__ == '__main__': unittest.main()
