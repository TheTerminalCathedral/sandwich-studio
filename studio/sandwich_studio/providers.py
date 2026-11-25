"""Optional READ-ONLY project provider (Phase 3C).

Some projects keep their story, character references and historical page decisions in their own formats. A provider
is a small module, kept OUTSIDE this product and passed explicitly with `serve --provider <file.py>`, that projects
those records into the generic shapes the Studio shows. The product never ships or discovers providers; without one,
the Studio works exactly as before.

Contract (`API = 'SANDWICH_STUDIO_PROVIDER/v1'`, module-level `create(project_root) -> provider`):
  info()            -> {'name', 'decisions_writable': bool, 'note'}
  pages()           -> [{'id', 'title', 'order', 'lettering_page': <page id in sandwich-project.json> | None,
                         'states': [str], 'recorded': [{'kind', 'status', 'detail', 'image': <asset key> | None,
                         'current': bool, 'facts': {..}}], 'diagnostics': [str]}]
  story()           -> {'title', 'state', 'sources': [{'role', 'path', 'sha256', 'current'}],
                        'sections': [{'title', 'items': [{'label', 'detail', 'pages': [ids]}]}], 'note'}
  masters()         -> {'masters': [{'id', 'name', 'role', 'description', 'state', 'assigned_pages': [ids],
                         'assets': [{'key', 'label', 'sha256', 'current', 'status'}], 'issues': [str]}], 'note'}
  asset(key)        -> path of a file the provider itself references (it must refuse anything else)
Providers are read-only BY CONTRACT: they must never write, and recorded decisions are shown as the project recorded them.

TRUST: a provider is ordinary Python code that the Studio runs inside its own process with your full user rights
(the core cannot enforce "read-only"; /provider-asset serves whatever file the provider returns). Only pass a
provider you wrote or trust, exactly as you would only run a script you trust."""
import importlib.util
from pathlib import Path

API = 'SANDWICH_STUDIO_PROVIDER/v1'
STATES = ('WORKING', 'SAVED', 'SELECTED', 'FINAL', 'STALE', 'MISSING_OR_UNSUPPORTED')


class ProviderError(ValueError):
    pass


def load(path, project_root):
    p = Path(path).resolve()
    if not p.is_file() or p.suffix != '.py': raise ProviderError('PROVIDER_FILE_INVALID')
    product = Path(__file__).resolve().parents[1]
    if p.is_relative_to(product): raise ProviderError('PROVIDER_INSIDE_PRODUCT: providers are kept outside the product')
    spec = importlib.util.spec_from_file_location('sandwich_project_provider', p); mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
    if getattr(mod, 'API', None) != API: raise ProviderError('PROVIDER_API_UNSUPPORTED')
    prov = mod.create(Path(project_root).resolve())
    info = prov.info()
    if not isinstance(info, dict) or info.get('decisions_writable') not in (True, False): raise ProviderError('PROVIDER_INFO_INVALID')
    return prov


def check_page(entry):
    """Light shape check so a provider cannot invent states the Studio does not define."""
    bad = [s for s in entry.get('states', []) if s not in STATES]
    if bad: raise ProviderError('PROVIDER_STATE_UNKNOWN: ' + ', '.join(bad))
    return entry
