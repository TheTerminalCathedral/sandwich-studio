"""What belongs in a release: a positive list of the files under studio/. Standard library only."""
import fnmatch, hashlib, json, os, subprocess
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
# A * stays within one folder: 'tests/*.py' does not accept tests/more/x.py.
ALLOW = ['README.md', '.gitignore', '.gitattributes', 'Start-Sandwich-Studio.cmd', 'LICENSE', 'NOTICE', 'LICENSE_POLICY.md',
         'ATTRIBUTION.md', 'AGENTS.md', 'INSTALL-HUMAN.md', 'INSTALL-CODEX.md', 'INSTALL-ANTIGRAVITY.md', 'HUMAN-SANDWICH.md', 'WORKFLOW.md',
         'STORY-HANDOFF.md', 'PROJECTS.md', 'AGENT-ACTIONS.md', 'OPERATIONS.md', 'UPGRADE.md', 'RELEASING.md', 'SECURITY.md',
         'PRIVACY.md', 'THIRD_PARTY_NOTICES.md', 'package.json', 'package-lock.json', 'requirements.txt',
         '.agents/skills/sandwich-studio/SKILL.md',
         'docs/*.md', 'scripts/*.ps1', 'tools/*.py', 'tests/*.py',
         'tests/word_fingerprints.json', 'sandwich_lettering/*.py', 'sandwich_lettering/*.cjs', 'sandwich_lettering/web/*',
         'sandwich_lettering/inherited/*', 'sandwich_studio/*.py', 'sandwich_studio/web/*']
# Licence texts of others, and what belongs to them, are named one by one.
LICENCE_TEXTS = frozenset((Path(__file__).parent / 'licence_texts.txt').read_text(encoding='utf-8').split('\n')) - {''} | {
    'third_party/INVENTORY.json', 'third_party/canvas-0.1.100.RECONSTRUCTED.Cargo.lock'}
# Examples are named one by one, so that nobody's comic is taken for one.
EXAMPLES = frozenset('''
examples/story-handoff-kettle-lighthouse/scenes/SC01.md
examples/story-handoff-kettle-lighthouse/scenes/SC02.md
examples/story-handoff-kettle-lighthouse/story-handoff.json
examples/story-handoff-kettle-lighthouse/synopsis.md
examples/story-handoff-kettle-lighthouse/visual-notes.md
examples/synthetic-connected-project/art/PAGE_001_ART.png
examples/synthetic-connected-project/fonts/FONT_TEST_QUALIFICATION.json
examples/synthetic-connected-project/fonts/comic-neue/ComicNeue-Bold.ttf
examples/synthetic-connected-project/fonts/comic-neue/ComicNeue-BoldItalic.ttf
examples/synthetic-connected-project/fonts/comic-neue/ComicNeue-Italic.ttf
examples/synthetic-connected-project/fonts/comic-neue/ComicNeue-Regular.ttf
examples/synthetic-connected-project/fonts/comic-neue/OFL.txt
examples/synthetic-connected-project/fonts/comic-neue/PROVENANCE.json
examples/synthetic-connected-project/lettering/LETTERING_STYLE.json
examples/synthetic-connected-project/pages/PAGE_001/BOLD_FACE_QUALIFICATION.json
examples/synthetic-connected-project/pages/PAGE_001/DIALOGUE_BINDING.json
examples/synthetic-connected-project/pages/PAGE_001/FONT_SOURCE_BINDING.json
examples/synthetic-connected-project/pages/PAGE_001/INITIAL_STATE.json
examples/synthetic-connected-project/sandwich-project.json
examples/synthetic-project/art/PAGE_001_ART.png
examples/synthetic-project/fonts/FONT_TEST_QUALIFICATION.json
examples/synthetic-project/fonts/comic-neue/ComicNeue-Regular.ttf
examples/synthetic-project/fonts/comic-neue/OFL.txt
examples/synthetic-project/fonts/comic-neue/PROVENANCE.json
examples/synthetic-project/lettering/LETTERING_STYLE.json
examples/synthetic-project/pages/PAGE_001/DIALOGUE_BINDING.json
examples/synthetic-project/pages/PAGE_001/FONT_SOURCE_BINDING.json
examples/synthetic-project/pages/PAGE_001/INITIAL_STATE.json
examples/synthetic-project/sandwich-project.json
'''.split())
DENY = ['*/__pycache__/*', '*.pyc', '*/FACE_CATALOG.json', '*.superseded-*', '*STUDIO_WRITER.lock', '*.pending', '.venv/*', 'node_modules/*']
LICENCE_FILES = {
    'LICENSE': 'cfc7749b96f63bd31c3c42b5c471bf756814053e847c10f3eb003417bc523d30',
    'NOTICE': '69bd0f95107453dfdc57cf5e0a06ae0d4d4fb237c79e321bb50071b57342e76e',
    'ATTRIBUTION.md': 'add0a8a97d45e9d6c833e209d722ee581c562a17490fdbc19c89ce70dc5a0c8e',
    'LICENSE_POLICY.md': '618abc2b9e64af6554f46d6f6f8a764c685f286557a69a9d978426e96187c169',
    'THIRD_PARTY_NOTICES.md': '4261a35494d7ebdbc2ac02173792ec54e7af909463e377cfbecca06f43807ae7'}

# Frozen builds: identity, SHA-256 of the manifest. Never change an entry; add a new one after its review (docs/MAINTENANCE.md).
FROZEN = {'0.4.0-beta.1': ('6c5a3e3279c998cee1d0f921e6d71c1a4eb6a53cf327bc6e5b8c8a4c99989718',
                           '37566f76484d89a535c7859913388ff3f6b48509b4647dda9d280c3ab0ebe1af'),
          '0.7.0-beta.1': ('beb413eb2c449f790333e2a1bf39f20e240b0caaa551ecf3e4eb7ee18dc2ec1d',
                           'e478b3b314278cbfda62dd1dc2ff3302ad541c0345230cf39a5c0618bf30ef72'),
          '0.8.0-beta.1': ('231c63bdbc6b68d85e12142104fdfc773acd681a5dc3b87b0f843cf7acd23e57',
                           '1faa1aaaa5bab8f46ad30512968307874cfc3f2fd2c17a7d3d9582c37e0627fe'),
          '0.9.0-beta.1': ('7df3e25df72b61e5d20d2d78abbd614a16860d790760e7e3662bda38ad448911',
                           'e8c01dd191afa6b2306589ff096a1f0e0156509620bc40f6c6d3da5380572758'),
          '0.9.1-beta.1': ('3d3f5245d60f89eb4d557a15f55b10d7836bfc1732f40b4cf872b97b7e0636a6',
                           '25b6ff56c2ec55202d463f2fdc2c901eac962354f6c61fb01616f84807dd86c0')}


def sha(b): return hashlib.sha256(b).hexdigest()


def on_list(f):
    parts = f.split('/')

    def allowed(pat):
        want = pat.split('/')
        return len(want) == len(parts) and all(map(fnmatch.fnmatchcase, parts, want))
    if any(fnmatch.fnmatchcase(f, d) or fnmatch.fnmatchcase('/' + f, d) for d in DENY): return False
    return f in EXAMPLES or f in LICENCE_TEXTS or any(map(allowed, ALLOW))


def inventory(files): return [{'path': f, 'sha256': sha(b), 'bytes': len(b)} for f, b in sorted(files.items())]


def identity(inv): return sha(''.join(f"{x['path']}\t{x['bytes']}\t{x['sha256']}\n" for x in inv).encode())


def git(*a, stdin=None):
    """Git in this repository: not in another one that the environment names, and without replaced objects."""
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith('GIT_')} | {'GIT_NO_REPLACE_OBJECTS': '1', 'GIT_OPTIONAL_LOCKS': '0'}
    try: return subprocess.run(['git', '--no-replace-objects', *a], cwd=REPO, env=env, input=stdin, capture_output=True, check=True).stdout
    except OSError as e: raise SystemExit(f'refusing: Git cannot be started: {e}')
    except subprocess.CalledProcessError as e:
        raise SystemExit(f"refusing: git {a[0]} failed: {e.stderr.decode('utf-8', 'replace').strip()[:300]}")


def own_repository():
    try: top = Path(git('rev-parse', '--show-toplevel').decode('utf-8').strip())
    except SystemExit as e:
        if str(e).startswith('refusing: git rev-parse failed'): return False
        raise
    return top.exists() and top.samefile(REPO)


def resolve(commit):
    """The full id of a commit; a name that looks like an option is only a name."""
    try: return git('rev-parse', '--verify', '--end-of-options', commit + '^{commit}').decode().strip()
    except SystemExit: raise SystemExit(f'refusing: {commit!r} is not a commit here') from None


TOOL_FILES = ('build_release.py', 'licence_texts.txt', 'release_files.py', 'verify_repository.py')


def working_tools(blobs):
    """The tool files that run but are not the ones in blobs, the checked content."""
    here = Path(__file__).resolve().parent
    return [f'tools/{n}' for n in TOOL_FILES if (here / n).read_bytes() != blobs.get(f'tools/{n}')]


def content(commit=None):
    """({path: bytes}, problems) of the staged files, or of a commit. Never of the working files."""
    rows = git('ls-tree', '-r', '-z', '--full-tree', commit) if commit else git('ls-files', '-s', '-z')
    bad = []; want = []
    for row in rows.decode('utf-8').split('\0'):
        if not row: continue
        meta, path = row.split('\t', 1); m = meta.split()
        mode, blob, stage = (m[0], m[2], '0') if commit else m
        if mode != '100644' or stage != '0': bad.append(f'not an ordinary file: {path} (mode {mode}, stage {stage})')
        else: want.append((path, blob))
    out = git('cat-file', '--batch', stdin=''.join(b + '\n' for _, b in want).encode()); at = 0; blobs = {}
    for path, blob in want:
        end = out.index(b'\n', at); head = out[at:end].decode().split()
        if len(head) != 3 or head[0] != blob or head[1] != 'blob': raise SystemExit(f'refusing: Git cannot read {path}')
        n = int(head[2]); blobs[path] = out[end + 1:end + 1 + n]; at = end + n + 2
    return blobs, bad
