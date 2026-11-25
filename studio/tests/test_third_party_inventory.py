"""Third-party inventory consistency (Phase 2D). Technical and provenance checks only; none of this is a legal review.

Checks: inventory schema and status values; every referenced licence text exists and matches LICENSES/SHA256SUMS.txt;
the reconstructed Cargo.lock and the inventory agree; package-lock.json pins the inventoried canvas packages; the
installed native binary (when installed) is the inventoried one and is resolved from this installation's own
node_modules and is the module actually loaded; included components carry a substantive licence text; no machine-specific
paths anywhere in the tree. Note: the 17/63 counts and the lock<->inventory checksums are produced by the same unpublished
generator, so those checks guard against drift and hand edits, not against generator errors."""
import hashlib, json, os, re, subprocess, tomllib, unittest
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
INV = os.path.join(ROOT, 'third_party', 'INVENTORY.json')
STATUSES = {'CONFIRMED_IN_DISTRIBUTION', 'CONFIRMED_IN_BUILD', 'SOURCE_DEPENDENCY_ONLY', 'LIKELY_BUT_UNVERIFIED', 'NOT_INCLUDED', 'UNKNOWN'}
NOTICE = {'TEXT_INCLUDED', 'TEXT_INCLUDED_WITH_PATENT_TERMS', 'NOT_REQUIRED_NOT_DISTRIBUTED', 'MISSING_HUMAN_REVIEW', 'NOT_DETERMINED'}
def load_json(p):
    with open(p, encoding='utf-8') as f: return json.load(f)
def read(p):
    with open(p, encoding='utf-8') as f: return f.read()
def sha(p):
    with open(p, 'rb') as f: return hashlib.sha256(f.read()).hexdigest()
class Inventory(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.inv = load_json(INV)
        cls.sums = dict(reversed(l.split('  ', 1)) for l in read(os.path.join(ROOT, 'LICENSES', 'SHA256SUMS.txt')).splitlines() if l)
    def test_schema_and_status_values(self):
        self.assertEqual(self.inv['schema'], 'SANDWICH_THIRD_PARTY_INVENTORY/v1')
        for c in self.inv['components']:
            for k in ('name', 'kind', 'version', 'source_url', 'license_expression', 'license_texts', 'inclusion_status', 'distribution_status', 'notice_status', 'unresolved', 'evidence'):
                self.assertIn(k, c, c['name'])
            self.assertIn(c['inclusion_status'], STATUSES, c['name']); self.assertIn(c['notice_status'], NOTICE, c['name'])
            for e in c['evidence']: self.assertIn(e, self.inv['evidence'], (c['name'], e))
            if c['inclusion_status'] in ('CONFIRMED_IN_DISTRIBUTION', 'CONFIRMED_IN_BUILD', 'LIKELY_BUT_UNVERIFIED') and c['notice_status'] not in ('MISSING_HUMAN_REVIEW', 'NOT_DETERMINED'):
                self.assertTrue(c['license_texts'], f"{c['name']} is included but has no licence text")
    def test_licence_texts_present_and_hashed(self):
        on_disk = set()
        for dp, dn, fn in os.walk(os.path.join(ROOT, 'LICENSES')):
            for f in fn:
                rel = os.path.relpath(os.path.join(dp, f), os.path.join(ROOT, 'LICENSES')).replace(os.sep, '/')
                if rel != 'SHA256SUMS.txt': on_disk.add(rel)
        self.assertEqual(on_disk, set(self.sums), 'SHA256SUMS.txt must list exactly the files present')
        for rel, h in self.sums.items(): self.assertEqual(sha(os.path.join(ROOT, 'LICENSES', rel)), h, rel)
        for c in self.inv['components']:
            for t in c['license_texts']:
                self.assertTrue(t.startswith('LICENSES/') and t[len('LICENSES/'):] in self.sums, (c['name'], t))
    def test_reconstructed_lock_matches_inventory(self):
        lock = tomllib.loads(read(os.path.join(ROOT, 'third_party', 'canvas-0.1.100.RECONSTRUCTED.Cargo.lock')))
        locked = {(p['name'], p['version']): p.get('checksum') for p in lock['package'] if p.get('source')}
        crates = [c for c in self.inv['components'] if c['kind'] == 'rust-crate']
        self.assertEqual(len(crates), len(locked), 'every reconstructed registry package is classified exactly once')
        for c in crates:
            self.assertIn((c['name'], c['version']), locked, c['name'])
            self.assertEqual(c['checksum']['value'], locked[(c['name'], c['version'])], c['name'])
        confirmed = {f"{c['name']}-{c['version']}" for c in crates if c['inclusion_status'] == 'CONFIRMED_IN_DISTRIBUTION'}
        self.assertEqual(len(confirmed), 17)
        self.assertTrue(all(c['inclusion_status'] == 'NOT_INCLUDED' for c in crates if c['role'] != 'LINKED'))
        self.assertEqual(sum(c['role'] == 'LINKED' for c in crates), 63)
    def test_package_lock_pins_inventoried_packages(self):
        lock = load_json(os.path.join(ROOT, 'package-lock.json'))['packages']
        for p in self.inv['packages']:
            e = lock['node_modules/' + p['name']]
            self.assertEqual((e['version'], e['integrity']), (p['version'], p['integrity']), p['name'])
        self.assertEqual(load_json(os.path.join(ROOT, 'package.json'))['dependencies']['@napi-rs/canvas'], '0.1.100')
    def test_included_components_have_a_full_licence_text(self):
        # A pointer file (e.g. a 6-line COPYING) is not a licence text: require one reproduced file of substance (ISC is ~12 lines).
        for c in self.inv['components']:
            if c['notice_status'].startswith('TEXT_INCLUDED'):
                longest = max(len(read(os.path.join(ROOT, t)).splitlines()) for t in c['license_texts'])
                self.assertGreaterEqual(longest, 10, f"{c['name']}: only short pointer files reproduced")
    def test_installed_binary_is_the_inventoried_one(self):
        pkg = os.path.join(ROOT, 'node_modules', '@napi-rs', 'canvas-win32-x64-msvc')
        if not os.path.isdir(pkg): self.skipTest('native canvas not installed here (run npm ci)')
        files = next(p for p in self.inv['packages'] if p['name'] == '@napi-rs/canvas-win32-x64-msvc')['files']
        for f, h in files.items(): self.assertEqual(sha(os.path.join(pkg, f)), h, f)
        js = ("require('@napi-rs/canvas');const s=process.report.getReport().sharedObjects;"
              "console.log(JSON.stringify(s.filter(x=>x.toLowerCase().endsWith('skia.win32-x64-msvc.node'))))")
        r = subprocess.run(['node', '-e', js], cwd=ROOT, capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        loaded = json.loads(r.stdout.strip())
        self.assertEqual([os.path.realpath(x.removeprefix(chr(92) * 2 + '?' + chr(92))) for x in loaded], [os.path.realpath(os.path.join(pkg, 'skia.win32-x64-msvc.node'))], "the native module actually loaded must be this installation's own")
    def test_no_machine_specific_paths_anywhere_in_the_tree(self):
        # Generic machine/CI path patterns over every text file (JSON/escaped backslashes normalised). Project-specific
        # names are checked by release tooling and deliberately not listed in this public file.
        bs = chr(92) * 2  # an escaped backslash in a regex
        bad = re.compile('(?i)([a-z]:' + bs + 'users' + bs + '|/c/' + 'users/|/home/[a-z]|' + bs + 'appdata' + bs + '|runner' + 'admin)')
        skip = {'node_modules', '.venv', '__pycache__', '.git'}
        for dp, dn, fn in os.walk(ROOT):
            dn[:] = [d for d in dn if d not in skip]
            for f in fn:
                p = os.path.join(dp, f)
                with open(p, 'rb') as fh: raw = fh.read()
                if bytes([0]) in raw[:4096]: continue
                text = raw.decode('utf-8', 'replace').replace(chr(92) * 2, chr(92))
                m = bad.search(text)
                self.assertIsNone(m, (os.path.relpath(p, ROOT), m and m.group()))
if __name__ == '__main__': unittest.main()
