"""Writing project files so that a planted link can never turn the write into a write of another file.

Nothing is ever written into a file that was already there: the bytes go into a NEW file with an unpredictable name in
the same folder (created exclusively), and that file then takes the place of the old directory entry in one step. A hard
link at the old name therefore only loses its name here; the other file it points to keeps its bytes. Inside a project
the folder must really be where its path says: below the project folder no symbolic link or junction is accepted. On
Windows the folder is held open meanwhile, so that it and the folders above it cannot be exchanged between check and use.
A file that happens to have a name the program would like to use is never removed to make room.

Boundary: this protects against what was planted in a project (for example one received from others). A program that
runs as the same user at the same time can change that user's files directly; only the operating system can prevent it."""
import contextlib, os, secrets, shutil, time
from pathlib import Path

PROJECT = 'sandwich-project.json'


def refuse(what): raise ValueError('LINK_REFUSED: ' + what + ' is a link, or is reached through one. Nothing was written. Use an ordinary folder and file there.')


def is_link(p):
    p = Path(p); return p.is_symlink() or (hasattr(p, 'is_junction') and p.is_junction())


def project_of(p):
    """The outermost project folder that this path lies in, by its own spelling (a planted project file further in changes nothing)."""
    top = None
    for a in Path(p).parents:
        if os.path.lexists(a / PROJECT): top = a
    return top


def in_place(folder, top):
    """True if this existing folder really is where its path says, below the project."""
    if top is None: return not is_link(folder)
    same = lambda a: os.path.normcase(os.path.normpath(a))
    return same(os.path.realpath(folder)) == same(os.path.join(os.path.realpath(top), os.path.relpath(folder, top)))


def _open_folder(folder):
    import ctypes
    from ctypes import wintypes as t
    k = ctypes.WinDLL('kernel32', use_last_error=True); k.CreateFileW.restype = t.HANDLE; k.CreateFileW.argtypes = [t.LPCWSTR, t.DWORD, t.DWORD, ctypes.c_void_p, t.DWORD, t.DWORD, t.HANDLE]; k.CloseHandle.argtypes = [t.HANDLE]
    for i in range(20):  # another program may hold it for a moment
        h = k.CreateFileW(str(folder), 0x1, 0x3, None, 3, 0x02200000, None)  # list; others may read and write in it, not rename or delete it; the folder itself, never what a link points to
        if h not in (None, ctypes.c_void_p(-1).value): return lambda: k.CloseHandle(h)
        n = ctypes.get_last_error()
        if n != 32: raise OSError(None, 'the folder cannot be opened', str(folder), n)
        if i == 19: raise PermissionError(None, 'the folder is in use', str(folder), n)
        time.sleep(.05)


@contextlib.contextmanager
def folder(d):
    """A folder to write in: made if needed, proved to be in its place, and held there."""
    d = Path(os.path.abspath(d)); top = project_of(d / 'x')
    there = next(a for a in (d, *d.parents) if os.path.lexists(a))
    if (top is None or there.is_relative_to(top)) and not in_place(there, top): refuse(there.name)
    d.mkdir(parents=True, exist_ok=True); close = _open_folder(d) if os.name == 'nt' else (lambda: None)
    try:
        if not in_place(d, top): refuse(d.name)
        yield d
    finally: close()


def new(d, suffix='.tmp'):
    """(path, open file) of a file that did not exist. `d` is held by the caller."""
    while True:
        p = Path(d) / f'.{secrets.token_hex(8)}{suffix}'
        try: return p, open(p, 'xb')
        except FileExistsError: continue


@contextlib.contextmanager
def work_folder(d, prefix):
    """A new folder of our own in `d`, removed afterwards. A refusal of Windows is said at once (tempfile would try on and on)."""
    while True:
        w = Path(d) / (prefix + secrets.token_hex(8))
        try: w.mkdir(); break
        except FileExistsError: continue
    try: yield str(w)
    finally: shutil.rmtree(w, ignore_errors=True)


def put(p, data):
    """Write one whole file: a crash or a power loss leaves either the old content or the new, never a part of it."""
    p = Path(os.path.abspath(p)); tmp = None
    with folder(p.parent) as d:
        if is_link(p): refuse(p.name)
        try:
            try:
                tmp, f = new(d)
                with f: f.write(data); f.flush(); os.fsync(f.fileno())
            except OSError as ex: ex.filename = str(p); raise  # the name a creator knows
            for i in range(10):  # a virus scanner or a viewer may hold a file for a moment
                try: os.replace(tmp, p); tmp = None; return
                except PermissionError as ex:
                    if i == 9: raise PermissionError(ex.errno, ex.strerror, str(p), getattr(ex, 'winerror', None)) from None
                    time.sleep(.1)
        finally:
            if tmp is not None:  # this very file was made here
                with contextlib.suppress(OSError): tmp.unlink()


def move(a, b):
    """Rename within folders that are proved and held; whatever is at `a` is moved itself, never what it points to."""
    a, b = Path(os.path.abspath(a)), Path(os.path.abspath(b))
    with folder(a.parent), folder(b.parent): os.replace(a, b)


def remove(p, missing_ok=False):
    p = Path(os.path.abspath(p))
    with folder(p.parent): p.unlink(missing_ok=missing_ok)


def extend(p, keep, more):
    """Make an existing file hold its first `keep` bytes and then `more`, in place: only if it is this path itself and nothing else."""
    p = Path(os.path.abspath(p))
    with folder(p.parent):
        if is_link(p): refuse(p.name)
        with open(p, 'r+b') as f:
            if not own(f, p): raise PermissionError(13, 'in use', str(p))
            f.truncate(keep); f.seek(0, 2); f.write(more); f.flush(); os.fsync(f.fileno())


def own(f, p):
    """The open file must be this path itself and nothing else: one name, not a link, in its place."""
    st = os.fstat(f.fileno()); l = os.lstat(p)
    return st.st_nlink == 1 and (st.st_dev, st.st_ino) == (l.st_dev, l.st_ino) and not is_link(p) and in_place(Path(p).parent, project_of(p))


def lock_file(p):
    """Open (or make) a lock file. Nothing is written into it."""
    p = Path(os.path.abspath(p))
    with folder(p.parent):
        if is_link(p): refuse(p.name)
        f = open(p, 'a+b')
        if not own(f, p): f.close(); refuse(p.name)
        return f


def log_file(p):
    """A new, empty file at this name, open for writing."""
    p = Path(os.path.abspath(p)); put(p, b''); f = open(p, 'r+b')
    if not own(f, p): f.close(); refuse(p.name)
    return f


class SafePath(type(Path())):
    """A path whose whole-file writes are done as above."""
    def write_bytes(self, data): put(self, bytes(data)); return len(data)
    def write_text(self, data, encoding=None, errors=None, newline=None): return self.write_bytes(data.encode(encoding or 'utf-8', errors or 'strict'))
