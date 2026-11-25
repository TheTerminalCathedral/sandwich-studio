"""Local checks of this repository. Reads only; no network. Stage your change, then run it before every commit:

    py -3.12 -B tools/verify_repository.py [--frozen 0.4.0-beta.1]

It checks the STAGED content (modes and bytes, not the working files): only expected paths; studio/ is exactly the positive list;
approved licence files and unchanged provenance; version numbers and lockfiles agree; no secrets, personal paths, addresses, or
other language outside studio/ (studio/ has its own language tests). With --frozen: studio/ is that exact build. A word search is
necessary, not sufficient: it cannot see a secret it does not know or a comic in a picture. Read the diff too."""
import hashlib, json, re, subprocess, sys
from release_files import EXAMPLES, FROZEN, LICENCE_FILES, REPO, identity, sha, on_list

FILES = {'.gitattributes', '.gitignore', '.github/pull_request_template.md', 'AGENTS.md', 'CHANGELOG.md', 'CONTRIBUTING.md', 'LICENSE', 'NOTICE',
         'README.md', 'docs/ARCHITECTURE.md', 'docs/CI_PLAN.md', 'docs/MAINTENANCE.md', 'docs/PROVENANCE.md', 'docs/ci/validate.yml',
         'tools/build_release.py', 'tools/release_files.py', 'tools/verify_repository.py'}  # a new file here is named on purpose
MANIFEST = re.compile(r'provenance/([0-9A-Za-z.-]+)/DISTRIBUTION_MANIFEST\.json')
BINARY = ('.png', '.ttf')
SECRET = re.compile('|'.join([
    r'gh[pousr]_[A-Za-z0-9]{30,}', r'github_pat_[A-Za-z0-9_]{30,}', r'\bsk-[A-Za-z0-9_-]{20,}', r'AKIA[0-9A-Z]{16}', r'xox[abprs]-[A-Za-z0-9-]{10,}',
    r'AIza[0-9A-Za-z_-]{35}', r'-----BEGIN [A-Z ]*PRIVATE KEY', r'npm_[A-Za-z0-9]{36}', r'\bhf_[A-Za-z0-9]{30,}', r'eyJ[A-Za-z0-9_-]{20,}\.[A-Za-z0-9_-]{20,}',
    r'''(?i:(?:password|passwd|api[_-]?key|client_secret|access_token))\s*[:=]\s*["'][^"'\s]{8,}["']''',
    r'SC-[0-9A-F]{8}-[0-9A-F]{24}']))
PERSONAL = re.compile(r'(?i:\b[a-z]:[\\/]+users[\\/]+(?!name|you|user|<|%|public)[a-z0-9]|/home/[a-z0-9]+/|/c/users/(?!name)[a-z0-9])|(?<![\w.])/Users/[A-Za-z0-9]+/')
MAIL = re.compile(r'[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+\.[A-Za-z][A-Za-z0-9.-]+')
MAIL_OK = re.compile(r'^studio/(LICENSES|third_party)/|(^|/)OFL\.txt$')  # published third-party texts carry their authors' public addresses


def git(*a): return subprocess.run(['git', *a], cwd=REPO, capture_output=True, check=True).stdout


def main(argv):
    bad = []; blobs = {}
    for row in git('ls-files', '-s', '-z').decode('utf-8').split('\0'):
        if not row: continue
        meta, path = row.split('\t', 1); mode, blob, stage = meta.split()
        if mode != '100644' or stage != '0': bad.append(f'not an ordinary file: {path} (mode {mode}, stage {stage})'); continue
        blobs[path] = git('cat-file', 'blob', blob)
    studio = {f[7:]: b for f, b in blobs.items() if f.startswith('studio/')}
    for f in blobs:
        if not (f in FILES or f.startswith('studio/') or MANIFEST.fullmatch(f)): bad.append(f'unexpected path: {f}')
    bad += [f'expected file is missing: {f}' for f in sorted(FILES - set(blobs))]
    bad += [f'not on the positive list: studio/{f}' for f in studio if not on_list(f)]
    ex = {f for f in studio if f.startswith('examples/')}
    if ex != EXAMPLES: bad.append(f'the examples differ from the named ones: {sorted(ex ^ EXAMPLES)[:5]}')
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
    inv = [{'path': f, 'sha256': sha(b), 'bytes': len(b)} for f, b in sorted(studio.items())]; ident = identity(inv)
    for v, (want, manifest_sha) in FROZEN.items():
        raw = blobs.get(f'provenance/{v}/DISTRIBUTION_MANIFEST.json', b'')
        if sha(raw) != manifest_sha: bad.append(f'the manifest of the frozen {v} changed')
        if ver == v and ident != want: bad.append(f'studio/ says {v} but is not the frozen {v}: a changed product needs a new version')
    if '--frozen' in argv:
        v = argv[argv.index('--frozen') + 1]
        if v not in FROZEN or FROZEN[v][0] != ident: bad.append(f'studio/ is not the frozen {v}')
    print(json.dumps({'staged': len(blobs), 'studio_files': len(inv), 'version': ver, 'identity': ident, 'problems': bad}, indent=1))
    return 2 if bad else 0


if __name__ == '__main__': sys.exit(main(sys.argv[1:]))
