"""Local checks of this repository. Reads only; no network. Stage your change, then run it before every commit:

    py -3.12 -B tools/verify_repository.py [--frozen 0.4.0-beta.1] [--commit HEAD]

It checks the STAGED content (modes and bytes, not the working files), or a commit: only expected paths; only known versions in provenance/; studio/ is exactly the positive list;
approved licence files and unchanged provenance; version numbers and lockfiles agree; no secrets, personal paths, addresses, or
other language outside studio/ (studio/ has its own language tests). With --frozen: studio/ is that exact build. A word search is
necessary, not sufficient: it cannot see a secret it does not know or a comic in a picture. Read the diff too."""
import argparse, hashlib, json, re, sys
from release_files import EXAMPLES, FROZEN, LICENCE_FILES, LICENCE_TEXTS, content, identity, inventory, on_list, own_repository, sha

FILES = {'.gitattributes', '.gitignore', '.github/pull_request_template.md', 'AGENTS.md', 'CHANGELOG.md', 'CONTRIBUTING.md', 'LICENSE', 'NOTICE',
         'README.md', 'docs/ARCHITECTURE.md', 'docs/CI_PLAN.md', 'docs/MAINTENANCE.md', 'docs/PROVENANCE.md', 'docs/ci/validate.yml',
         'tools/build_release.py', 'tools/licence_texts.txt', 'tools/release_files.py', 'tools/verify_repository.py',
         'tools/tests/test_repository_tools.py'}  # a new file here is named on purpose
SCHEMA = 'SANDWICH_DISTRIBUTION_MANIFEST/v2'
BINARY = ('.png', '.ttf')
SECRET = re.compile('|'.join([
    r'gh[pousr]_[A-Za-z0-9]{30,}', r'github_pat_[A-Za-z0-9_]{30,}', r'\bsk-[A-Za-z0-9_-]{20,}', r'AKIA[0-9A-Z]{16}', r'xox[abprs]-[A-Za-z0-9-]{10,}',
    r'AIza[0-9A-Za-z_-]{35}', r'-----BEGIN [A-Z ]*PRIVATE KEY', r'npm_[A-Za-z0-9]{36}', r'\bhf_[A-Za-z0-9]{30,}', r'eyJ[A-Za-z0-9_-]{20,}\.[A-Za-z0-9_-]{20,}',
    r'''(?i:(?:password|passwd|api[_-]?key|client_secret|access_token))\s*[:=]\s*["'][^"'\s]{8,}["']''',
    r'SC-[0-9A-F]{8}-[0-9A-F]{24}']))
PERSONAL = re.compile(r'(?i:\b[a-z]:[\\/]+users[\\/]+(?!name|you|user|<|%|public)[a-z0-9]|/home/[a-z0-9]+/|/c/users/(?!name)[a-z0-9])|(?<![\w.])/Users/[A-Za-z0-9]+/')
MAIL = re.compile(r'[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+\.[A-Za-z][A-Za-z0-9.-]+')
MAIL_OK = re.compile(r'^studio/(LICENSES|third_party)/|(^|/)OFL\.txt$')  # published third-party texts carry their authors' public addresses


def provenance(v, raw):
    """What is wrong with the manifest of version v."""
    want, manifest_sha = FROZEN[v]
    if sha(raw) != manifest_sha: return [f'the manifest of the frozen {v} changed or is missing']
    try:
        m = json.loads(raw); c = m['candidate_identity']
        pack = [x['sha256'] for x in m['files'] if x['path'] == 'package.json']
        if m['schema'] != SCHEMA: return [f'the manifest of {v} has an unrecognized schema']
        if not c['value'] == identity(m['files']) == want or c['file_count'] != len(m['files']): return [f'the manifest of {v} describes another build']
        if pack != [m['lockfiles']['package.json']]: return [f'the manifest of {v} contradicts itself about package.json']
    except (KeyError, TypeError, ValueError) as e: return [f'unreadable manifest of {v}: {e}']
    return []


def check(blobs, frozen=None):
    """(summary, problems) of the content {path: bytes}"""
    bad = []
    studio = {f[7:]: b for f, b in blobs.items() if f.startswith('studio/')}
    known = {f'provenance/{v}/DISTRIBUTION_MANIFEST.json' for v in FROZEN}
    for f in blobs:
        if f.startswith('provenance/') and f not in known: bad.append(f'not the manifest of a version in FROZEN: {f}')
        elif not (f in FILES or f in known or f.startswith('studio/')): bad.append(f'unexpected path: {f}')
    bad += [f'expected file is missing: {f}' for f in sorted(FILES - set(blobs))]
    bad += [f'not on the positive list: studio/{f}' for f in studio if not on_list(f)]
    ex = {f for f in studio if f.startswith('examples/')}
    if ex != EXAMPLES: bad.append(f'the examples differ from the named ones: {sorted(ex ^ EXAMPLES)[:5]}')
    texts = {f for f in studio if f.startswith(('LICENSES/', 'third_party/'))}
    if texts != LICENCE_TEXTS: bad.append(f'the licence texts differ from the named ones: {sorted(texts ^ LICENCE_TEXTS)[:5]}')
    for k, v in LICENCE_FILES.items():
        if sha(studio.get(k, b'')) != v: bad.append(f'licence file changed: studio/{k}')
    for k in ('LICENSE', 'NOTICE'):
        if blobs.get(k) != studio.get(k): bad.append(f'{k} differs from studio/{k}')
    try:
        ver = json.loads(studio['package.json'])['version']
        if json.loads(studio['package-lock.json'])['version'] != ver or f"VERSION = '{ver}'".encode() not in studio['sandwich_studio/version.py']: bad.append('the version numbers differ')
        if b'--hash=sha256:' not in studio['requirements.txt']: bad.append('requirements.txt is not hash-locked')
        prints = set(json.loads(studio['tests/word_fingerprints.json'])['fingerprints'])  # as in studio/tests/test_english_gate.py
    except (KeyError, ValueError) as e: bad.append(f'unreadable product file: {e}'); ver, prints = None, set()
    letters = set(map(chr, (0xe6, 0xf8, 0xe5, 0xc6, 0xd8, 0xc5)))

    def foreign(text): return [w for w in re.findall(r'[^\W\d_]+', text) if set(w) & letters or hashlib.sha256(('word:' + w.lower()).encode()).hexdigest()[:12] in prints]
    for f, b in blobs.items():
        t = b.decode('latin-1'); binary = f.endswith(BINARY)
        if not binary and b'\0' in b: bad.append(f'not plain text: {f}')
        bad += [f'possible secret in {f} at {m.start()}' for m in SECRET.finditer(t)]
        bad += [f'machine path in {f}: {m.group(0)}' for m in PERSONAL.finditer(t)]
        if binary: continue
        try: u = b.decode('utf-8')
        except UnicodeDecodeError:
            u = ''
            if not f.startswith('studio/LICENSES/'): bad.append(f'not UTF-8 text: {f}')
        if not MAIL_OK.search(f): bad += [f'address in {f}: {m.group(0)}' for m in MAIL.finditer(t)]
        if not f.startswith('studio/'):
            w = foreign(u)
            if w: bad.append(f'other language in {f}: {w[:5]}')
    inv = inventory(studio); ident = identity(inv)
    for v, (want, _) in FROZEN.items():
        bad += provenance(v, blobs.get(f'provenance/{v}/DISTRIBUTION_MANIFEST.json', b''))
        if ver == v and ident != want: bad.append(f'studio/ says {v} but is not the frozen {v}: a changed product needs a new version')
    if frozen and (frozen not in FROZEN or FROZEN[frozen][0] != ident): bad.append(f'studio/ is not the frozen {frozen}')
    return {'files': len(blobs), 'studio_files': len(inv), 'version': ver, 'identity': ident}, bad


def main(argv):
    a = argparse.ArgumentParser(allow_abbrev=False); a.add_argument('--frozen'); a.add_argument('--commit'); a = a.parse_args(argv)
    if not own_repository(): raise SystemExit('refusing: this folder is not the top of a Git repository')
    blobs, bad = content(a.commit); summary, more = check(blobs, a.frozen)
    print(json.dumps({'checked': a.commit or 'staged', **summary, 'problems': bad + more}, indent=1))
    return 2 if bad or more else 0


if __name__ == '__main__': sys.exit(main(sys.argv[1:]))
