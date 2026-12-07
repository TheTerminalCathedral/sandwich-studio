"""Sandwich Studio lettering core (TEST_ONLY drafts; no approvals here)."""
__version__ = '0.6.0b3'

import sys as _sys


def _report(kind, ex, tb, _next=_sys.excepthook):
    """A command of this package that stops with an error says so in one English line, then where it happened. (The text of a
    chained system error would be in the language of the computer.)"""
    if not issubclass(kind, Exception): return _next(kind, ex, tb)
    import traceback
    from .english import said
    words = said(ex)
    for f in traceback.extract_tb(tb)[-4:]: print(f'  at {f.filename.replace(chr(92), "/").rsplit("/", 1)[-1]}:{f.lineno} {f.name}', file=_sys.stderr)
    print('sandwich-lettering: ' + (f'{kind.__name__}: {words}' if kind in (ImportError, IndexError, TypeError, AttributeError, AssertionError, RuntimeError) and words else words or kind.__name__), file=_sys.stderr)


if _sys.argv and _sys.argv[0] == '-m' or _sys.argv and 'sandwich_lettering' in _sys.argv[0].replace(chr(92), '/'): _sys.excepthook = _report
