"""Explicit project-root configuration. No discovery, no default project, no absolute paths in data."""
import hashlib, json, os
from pathlib import Path, PurePosixPath
from .safe_files import SafePath

SCHEMA = 'SANDWICH_STUDIO_PROJECT/v0.1-EXPERIMENT'
ENV = 'SANDWICH_STUDIO_PROJECT'


class ProjectError(ValueError):
    pass


def _relative(value, what):
    if not isinstance(value, str) or not value:
        raise ProjectError(f'PROJECT_PATH_INVALID: {what}')
    p = PurePosixPath(value)
    if p.is_absolute() or '\\' in value or ':' in value or '..' in p.parts:
        raise ProjectError(f'PROJECT_PATH_MUST_BE_RELATIVE: {what}')
    return value


def place(root, project_id):
    """A short name for exactly this project id in exactly this folder (a copy or a moved folder has another one)."""
    real = os.path.normcase(os.path.realpath(root)); st = os.stat(real)
    return hashlib.sha256(f'{project_id}|{real}|{st.st_dev}|{st.st_ino}'.encode('utf-8', 'surrogatepass')).hexdigest()[:8].upper()


def bound(root, project_id, given):
    if not isinstance(given, str) or given != place(root, project_id): raise ProjectError('PROJECT_BINDING_REQUIRED: this request does not name exactly this project. Nothing was changed. Use scripts/studio.ps1 (AGENT-ACTIONS.md).')


def straight(p, real, root):
    """True unless a link inside the project leads from this path to another place in it."""
    a = os.path.abspath(p)
    return not Path(a).is_relative_to(root) or os.path.normcase(a) == os.path.normcase(real)


def inside(root, relative, what='path'):
    """Resolve a project-relative path and refuse anything that lands outside the project root."""
    root = Path(root).resolve()
    p = (root / _relative(relative, what)).resolve()
    if not p.is_relative_to(root):
        raise ProjectError(f'PROJECT_PATH_ESCAPES_ROOT: {what}')
    if not straight(root / relative, p, root):
        raise ProjectError(f'LINK_REFUSED: {what}')
    return p


class Project:
    def __init__(self, root, data):
        self.root = root
        self.data = data
        self.project_id = data['project_id']
        self.lettering = data['lettering']
        self.pages = data['pages']

    def path(self, relative, what='path'):
        return inside(self.root, relative, what)

    def page_dir(self, page_id):
        if page_id not in self.pages:
            raise ProjectError(f'PAGE_NOT_IN_PROJECT: {page_id}')
        d = self.path(self.pages[page_id]['workspace'], 'page workspace')
        if not d.is_dir():
            raise ProjectError(f'PAGE_WORKSPACE_MISSING: {page_id}')
        return SafePath(d)  # what the lettering core writes directly into it never goes through a planted link


def resolve_root(explicit=None):
    value = explicit or os.environ.get(ENV)
    if not value:
        raise ProjectError(f'PROJECT_ROOT_REQUIRED: pass --project or set {ENV}')
    root = Path(value).resolve()
    if not (root / 'sandwich-project.json').is_file():
        raise ProjectError('PROJECT_FILE_MISSING: sandwich-project.json not found in the configured project root')
    return root


def load(root):
    root = Path(root).resolve()
    data = json.loads((root / 'sandwich-project.json').read_text(encoding='utf-8'))
    if data.get('schema') != SCHEMA:
        raise ProjectError('PROJECT_SCHEMA_UNSUPPORTED')
    for key in ('style', 'font'):
        binding = data['lettering'][key]
        _relative(binding['path'], 'lettering.' + key)
        if not isinstance(binding.get('sha256'), str) or len(binding['sha256']) != 64:
            raise ProjectError('PROJECT_BINDING_HASH_INVALID: lettering.' + key)
    for page_id, page in data['pages'].items():
        _relative(page['workspace'], 'pages.' + page_id)
    return Project(root, data)
