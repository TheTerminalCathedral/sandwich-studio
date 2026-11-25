"""What belongs in a release: a positive list of the files under studio/. Standard library only."""
import fnmatch, hashlib, json
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
STUDIO = REPO / 'studio'
ALLOW = ['README.md', '.gitignore', '.gitattributes', 'Start-Sandwich-Studio.cmd', 'LICENSE', 'NOTICE', 'LICENSE_POLICY.md',
         'ATTRIBUTION.md', 'AGENTS.md', 'INSTALL-HUMAN.md', 'INSTALL-CODEX.md', 'HUMAN-SANDWICH.md', 'WORKFLOW.md',
         'STORY-HANDOFF.md', 'PROJECTS.md', 'AGENT-ACTIONS.md', 'OPERATIONS.md', 'UPGRADE.md', 'RELEASING.md', 'SECURITY.md',
         'PRIVACY.md', 'THIRD_PARTY_NOTICES.md', 'package.json', 'package-lock.json', 'requirements.txt',
         'docs/*.md', 'scripts/*.ps1', 'LICENSES/*', 'third_party/*', 'tools/*.py', 'tests/*.py',
         'tests/word_fingerprints.json', 'sandwich_lettering/*.py', 'sandwich_lettering/*.cjs', 'sandwich_lettering/web/*',
         'sandwich_lettering/inherited/*', 'sandwich_studio/*.py', 'sandwich_studio/web/*']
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
    'LICENSE_POLICY.md': '016acfa10230620c2a92d463b353f5a7beca4edd7805048b9ff436cba853d827',
    'THIRD_PARTY_NOTICES.md': 'b806dbe7c633563d51343a210e061b817a515cd018121e3f3a1b39df511184ca'}

# Frozen builds: identity, SHA-256 of the manifest. Never change an entry; add a new one after its review.
FROZEN = {'0.4.0-beta.1': ('6c5a3e3279c998cee1d0f921e6d71c1a4eb6a53cf327bc6e5b8c8a4c99989718',
                           '37566f76484d89a535c7859913388ff3f6b48509b4647dda9d280c3ab0ebe1af')}


def sha(b): return hashlib.sha256(b).hexdigest()


def on_list(f):
    def hit(pats): return any(fnmatch.fnmatchcase(f, a) or fnmatch.fnmatchcase('/' + f, a) for a in pats)
    return (f in EXAMPLES or hit(ALLOW)) and not hit(DENY)


def listed(root=STUDIO):
    """(files on the positive list, every other file that is not an installed dependency or a cache)"""
    files = sorted(p.relative_to(root).as_posix() for p in Path(root).rglob('*') if p.is_file())
    take = [f for f in files if on_list(f)]
    rest = [f for f in files if f not in set(take) and not f.startswith(('.venv/', 'node_modules/')) and '__pycache__/' not in f]
    return take, rest


def inventory(root=STUDIO):
    out = []
    for f in listed(root)[0]:
        b = (Path(root) / f).read_bytes()
        out.append({'path': f, 'sha256': sha(b), 'bytes': len(b)})
    return out


def identity(inv): return sha(''.join(f"{x['path']}\t{x['bytes']}\t{x['sha256']}\n" for x in inv).encode())


def version(root=STUDIO): return json.loads((Path(root) / 'package.json').read_text(encoding='utf-8'))['version']
