"""What is wrong with a project file, in English, with one safe next step. Everything here only looks: nothing is
closed, replaced or deleted."""
import json, os, shutil
from pathlib import Path
from sandwich_lettering.english import said

KEEP = 'Do not delete or replace the file.'
GUIDE = {  # code: (existing work is safe, can be tried again, next step)
    'PROJECT_FILE_LOCKED': (True, True, 'Close the program that uses the file, then try again.'),
    'PROJECT_FILE_ACCESS_DENIED': (True, True, 'Give your Windows account permission to the file or folder, then try again.'),
    'PROJECT_FILE_MISSING': (False, False, 'Check that it is the right folder; otherwise restore a backup or an upgrade snapshot into a new folder.'),
    'PROJECT_FILE_DAMAGED': (False, False, 'Keep the folder as it is and restore a backup or an upgrade snapshot into a new folder.'),
    'SINGLE_WORKSPACE_WRITER_ALREADY_RUNNING': (True, True, 'Use the Studio that is already open, or close it and try again.'),
    'PROJECT_CHANGE_NOT_MADE': (True, True, 'Solve the named cause, then try again.'),
    'PROJECT_CHANGE_NOT_FINISHED': (True, True, 'Solve the named cause, then try again.'),
    'PROJECT_CHANGED_MEANWHILE': (True, True, 'Look at the project, then try again.'),
    'CHARACTER_CATALOG_ALTERED': (False, False, 'Restore a backup or an upgrade snapshot into a new folder.'),
    'PAGE_NOT_CREATED': (True, True, 'Solve the named cause, then create the page again.'),
    'EDIT_NOT_SAVED': (True, True, 'Solve the named cause, then make the edit again.'),
    'EDIT_STATE_UNKNOWN': (True, False, 'Close the program that uses the file, open the page again and look whether the edit is there.'),
    'PAGE_HISTORY_WAITING': (True, True, 'Close the program that uses the file, then try again.'),
    'SELECTED_NOT_RECORDED': (True, True, 'Solve the named cause, then the HUMAN can decide again.'),
    'FINAL_NOT_RECORDED': (True, True, 'Solve the named cause, then the HUMAN can decide again.'),
    'DECISION_STATE_UNKNOWN': (True, False, 'Run page.show and look whether the decision is recorded before doing anything else.'),
    'DECISION_COPY_WAITING': (True, True, 'Close the program that uses the file, then look at the page again. Do not ask for the decision again before that.'),
    'DECISION_NOT_RECORDED': (True, True, 'Solve the named cause, then the HUMAN can answer again.'),
    'LINK_REFUSED': (True, True, 'Put an ordinary file or folder there. A lock file holds no work: with the Studio and its editors closed, the HUMAN can move it out of the project.'),
    'FOLDER_WHERE_A_FILE_BELONGS': (True, True, 'With the Studio closed, the HUMAN can move that folder out of the project, then try again.'),
    'PAGE_STATE_UNKNOWN': (True, False, 'Run status and look whether the page is listed before doing anything else.'),
    'CONNECTION_REQUIRED': (True, False, 'Stop. Ask the HUMAN to press Connect AI Assistant in the Studio of the comic they mean, and to paste the message.'),
    'CONNECTION_INVALID': (True, False, 'Stop. Ask the HUMAN for the message from Connect AI Assistant.'),
    'CONNECTION_STALE': (True, False, 'Stop. Ask the HUMAN to press Connect AI Assistant again.'),
    'CONNECTION_VERSION_MISMATCH': (True, False, 'Stop. Ask the HUMAN which version they use, and to press Connect AI Assistant there.'),
    'WRONG_PROJECT': (True, False, 'Stop. Tell the HUMAN which comic this is. Do not look for another project.'),
    'STARTUP_FAILED': (None, True, 'Restart the computer and try again; then run doctor.')}


def guide(code):
    g = GUIDE.get(code)
    return {'existing_work_is_safe': g[0], 'can_be_retried': g[1], 'next': g[2]} if g else {}


def probe(p, access):
    """The Windows error number of opening this existing file or folder while allowing everyone else everything (0 = fine)."""
    import ctypes
    from ctypes import wintypes as t
    k = ctypes.WinDLL('kernel32', use_last_error=True); k.CreateFileW.restype = t.HANDLE; k.CreateFileW.argtypes = [t.LPCWSTR, t.DWORD, t.DWORD, ctypes.c_void_p, t.DWORD, t.DWORD, t.HANDLE]; k.CloseHandle.argtypes = [t.HANDLE]
    h = k.CreateFileW(str(p), access, 7, None, 3, 0x02000000, None)
    if h in (None, ctypes.c_void_p(-1).value): return ctypes.get_last_error()
    k.CloseHandle(h); return 0


def state(p):
    """OK, MISSING, LOCKED, DENIED or UNKNOWN. Looks only."""
    p = Path(p)
    try: st = os.stat(p)
    except FileNotFoundError: return 'MISSING'
    except OSError as ex: return 'DENIED' if ex.errno == 13 else 'UNKNOWN'
    if os.name != 'nt': return 'OK' if os.access(p, os.R_OK | os.W_OK) else 'DENIED'
    for access in (0x80000000, 0x40000000, 0x00010000):  # read, write, replace
        n = probe(p, access)
        if n in (32, 33): return 'LOCKED'
        if n == 5: return 'DENIED'
        if n: return 'UNKNOWN'
    if p.is_file():
        if st.st_file_attributes & 1: return 'DENIED'
        try:
            with open(p, 'rb') as f: f.read()
        except OSError: return 'LOCKED'  # a part of it is locked
    return 'OK'


def about(p):
    """One coded sentence about a file that cannot be used, or None if nothing is wrong with it now."""
    p = Path(p); p = p.with_name(p.name[:-4]) if p.name.endswith('.tmp') else p; s = state(p); n = p.name
    if s in ('MISSING', 'OK') and os.name == 'nt' and p.parent.is_dir() and 5 in (probe(p.parent, 0x2), probe(p.parent, 0x4)): s, n = 'DENIED', p.parent.name  # no new files or folders in it
    if s == 'LOCKED': return f'PROJECT_FILE_LOCKED: {n} is in use by another program. Close that program (an editor, a viewer, a backup or sync tool), then try again. {KEEP}'
    if s == 'DENIED': return f'PROJECT_FILE_ACCESS_DENIED: Windows does not let your account use {n}. Check that it is not write-protected and that you may change the project folder, then try again. {KEEP}'
    if s == 'MISSING': return f'PROJECT_FILE_MISSING: {n} is not there. Check that this is the right project folder; otherwise restore a backup or an upgrade snapshot into a new folder.'
    return None


def explain(ex, root=None, startup=False):
    """An exception as one coded English message. Errors that already carry a code are returned as they are."""
    if isinstance(ex, (json.JSONDecodeError, UnicodeDecodeError)):
        n = damaged(root) if root else None
        return f'PROJECT_FILE_DAMAGED: {n} is cut off or damaged and was left as it is. Keep the folder and restore a backup or an upgrade snapshot into a new folder.' if n else said(ex)
    if isinstance(ex, shutil.Error) and ex.args and isinstance(ex.args[0], list): return next((m for m in (about(x[0]) for x in ex.args[0]) if m), said(ex))  # several files of one copy: the first with a known cause
    if not isinstance(ex, OSError): return said(ex)
    named = [f for f in (getattr(ex, 'filename2', None), ex.filename) if isinstance(f, (str, Path))]
    for f in named + ([Path(root) / 'sandwich-project.json'] if root else []):
        m = about(f)
        if m and not (m.startswith('PROJECT_FILE_MISSING') and not (isinstance(ex, FileNotFoundError) and root and Path(f).resolve().is_relative_to(Path(root).resolve()))): return m
    if named and (isinstance(ex, PermissionError) or getattr(ex, 'winerror', None) in (32, 33)):  # free again by now
        n = Path(named[0]).name
        if Path(named[0]).is_dir() and Path(named[0]).suffix in ('.json', '.jsonl', '.md', '.png', '.lock', '.log'): return f'FOLDER_WHERE_A_FILE_BELONGS: there is a folder named {n} where the program keeps a file. It was left as it is. Move that folder out of the project, then try again.'
        return f"PROJECT_FILE_LOCKED: {n[:-4] if n.endswith('.tmp') else n} could not be used for a moment (another program or a security tool). Try again. {KEEP}"
    return 'STARTUP_FAILED: ' + said(ex) + '. The cause is not known; nothing was repaired or removed.' if startup else said(ex)


def damaged(root):
    for rel in ('sandwich-project.json', 'sources/masters/MASTERS.json'):
        try: json.loads((Path(root) / rel).read_bytes().decode('utf-8'))
        except ValueError: return rel.split('/')[-1]
        except OSError: pass
    return None
