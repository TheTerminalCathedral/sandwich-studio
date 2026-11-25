"""Build a release folder and ZIP from the COMMITTED studio/ into a NEW folder outside this repository. It publishes nothing.

    py -3.12 -B tools/build_release.py <new-output-folder>

It takes the bytes from the current commit (HEAD), never from the working files, after the checks of verify_repository.py on that
commit. Uncommitted or untracked files, or tools that are not the committed ones, stop it. A frozen version is built only if the result
is that exact version. Another version takes the manifest text that is not derived from files from the newest frozen one, and is marked
as a candidate: review that text before freezing it."""
import io, json, sys, zipfile
from pathlib import Path
from release_files import FROZEN, REPO, content, git, identity, inventory, own_repository, sha
from verify_repository import check


def manifest(blobs, inv, ver):
    if ver in FROZEN and FROZEN[ver][0] != identity(inv): raise SystemExit(f'refusing: this is not the frozen {ver}. A changed product needs a new version')
    base = json.loads(blobs[f'provenance/{ver if ver in FROZEN else list(FROZEN)[-1]}/DISTRIBUTION_MANIFEST.json'])
    by = {x['path']: x['sha256'] for x in inv}
    base['candidate_identity'].update(value=identity(inv), file_count=len(inv), total_bytes=sum(x['bytes'] for x in inv))
    base['license']['files'] = {k: by[k] for k in base['license']['files']}
    base['lockfiles'] = {k: by[k] for k in base['lockfiles']}
    base['files'] = inv
    out = json.dumps(base, indent=1).replace('\n', '\r\n').encode()
    if ver in FROZEN and sha(out) != FROZEN[ver][1]: raise SystemExit(f'refusing: the manifest would not be the one of the frozen {ver}')
    return out


def source():
    """(commit, its content) after all checks"""
    if not own_repository(): raise SystemExit('refusing: this folder is not the top of a Git repository')
    commit = git('rev-parse', '--verify', 'HEAD^{commit}').decode().strip()
    changed = git('-c', 'core.fileMode=false', 'status', '--porcelain=v1', '-z', '-uall').decode('utf-8').strip('\0').split('\0')
    if changed != ['']: raise SystemExit(f'refusing: uncommitted or untracked files: {changed[:10]}')
    blobs, bad = content(commit)
    for p in sorted(Path(__file__).resolve().parent.glob('*')):  # the tools that run are the committed ones, whatever Git was told to overlook
        f = p.relative_to(REPO).as_posix()
        if p.is_file() and p.read_bytes() != blobs.get(f): raise SystemExit(f'refusing: {f} is not the committed file')
    summary, more = check(blobs)
    if bad or more: raise SystemExit('refusing: the commit has problems:\n' + '\n'.join((bad + more)[:20]))
    return commit, summary, blobs


def main(out):
    out = Path(out).resolve()
    if out.exists() or out.is_relative_to(REPO): raise SystemExit('refusing: name a new folder outside the repository')
    commit, summary, blobs = source(); ver = summary['version']; name = f'sandwich-studio-{ver}'
    data = {f[7:]: b for f, b in blobs.items() if f.startswith('studio/')}; inv = inventory(data)
    data['DISTRIBUTION_MANIFEST.json'] = manifest(blobs, inv, ver)
    raw = io.BytesIO()
    with zipfile.ZipFile(raw, 'x', zipfile.ZIP_DEFLATED) as a:
        for f in sorted(data, key=lambda f: f.lower().split('/')):  # order, date and attributes are fixed: the same files give the same ZIP
            i = zipfile.ZipInfo(f'{name}/{f}', (2026, 11, 23, 0, 0, 0)); i.compress_type = zipfile.ZIP_DEFLATED; i.create_system = 0
            a.writestr(i, data[f])
    raw = raw.getvalue(); h = sha(raw)
    for f, b in [(f'{name}/{f}', b) for f, b in data.items()] + [(f'{name}.zip', raw), ('SHA256SUMS.txt', f'{h}  {name}.zip\n'.encode())]:
        p = out / f; p.parent.mkdir(parents=True, exist_ok=True)
        with open(p, 'xb') as o: o.write(b)
    print(json.dumps({'commit': commit, 'version': ver, 'identity': identity(inv), 'files': len(inv), 'zip_sha256': h, 'status': 'frozen build' if ver in FROZEN else 'CANDIDATE, not reviewed'}, indent=1))


if __name__ == '__main__':
    if len(sys.argv) != 2: raise SystemExit(__doc__)
    main(sys.argv[1])
