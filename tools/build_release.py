"""Build a release folder and ZIP from studio/ into a NEW folder outside this repository. It publishes nothing.

    py -3.12 -B tools/build_release.py <new-output-folder>

It builds the working files. A frozen version is built only if the result is that exact version. Another version takes the manifest
text that is not derived from files from the newest frozen one, and is marked as a candidate: review that text before freezing it."""
import json, sys, zipfile
from pathlib import Path
from release_files import FROZEN, REPO, STUDIO, LICENCE_FILES, identity, inventory, listed, sha, version


def manifest(inv, ver):
    if ver in FROZEN and FROZEN[ver][0] != identity(inv): raise SystemExit(f'refusing: this is not the frozen {ver}. A changed product needs a new version')
    own = REPO / 'provenance' / (ver if ver in FROZEN else list(FROZEN)[-1]) / 'DISTRIBUTION_MANIFEST.json'
    base = json.loads(own.read_text(encoding='utf-8')); by = {x['path']: x['sha256'] for x in inv}
    base['candidate_identity'].update(value=identity(inv), file_count=len(inv), total_bytes=sum(x['bytes'] for x in inv))
    base['license']['files'] = {k: by[k] for k in base['license']['files']}
    base['lockfiles'] = {k: by[k] for k in base['lockfiles']}
    base['files'] = inv
    return json.dumps(base, indent=1).replace('\n', '\r\n').encode()


def main(out):
    out = Path(out).resolve()
    if out.exists() or out.is_relative_to(REPO): raise SystemExit('refusing: name a new folder outside the repository')
    take, rest = listed()
    if rest: raise SystemExit(f'refusing: files that are not on the positive list: {rest[:10]}')
    inv = inventory(); ver = version(); name = f'sandwich-studio-{ver}'
    for k, v in LICENCE_FILES.items():
        if sha((STUDIO / k).read_bytes()) != v: raise SystemExit(f'refusing: {k} is not the approved file')
    data = {x['path']: (STUDIO / x['path']).read_bytes() for x in inv}
    data['DISTRIBUTION_MANIFEST.json'] = manifest(inv, ver)
    for f, b in data.items():
        p = out / name / f; p.parent.mkdir(parents=True, exist_ok=True); p.write_bytes(b)
    z = out / f'{name}.zip'
    with zipfile.ZipFile(z, 'x', zipfile.ZIP_DEFLATED) as a:
        for f in sorted(data, key=lambda f: f.lower().split('/')):  # order, date and attributes are fixed: the same files give the same ZIP
            i = zipfile.ZipInfo(f'{name}/{f}', (2026, 11, 23, 0, 0, 0)); i.compress_type = zipfile.ZIP_DEFLATED; i.create_system = 0
            a.writestr(i, data[f])
    h = sha(z.read_bytes())
    (out / 'SHA256SUMS.txt').write_bytes(f'{h}  {z.name}\n'.encode())
    print(json.dumps({'version': ver, 'identity': identity(inv), 'files': len(inv), 'zip_sha256': h, 'status': 'frozen build' if ver in FROZEN else 'CANDIDATE, not reviewed'}, indent=1))


if __name__ == '__main__':
    if len(sys.argv) != 2: raise SystemExit(__doc__)
    main(sys.argv[1])
