"""The page draft on disk: one writer per page across processes, and a crash-safe head + history step.

Moving a draft changes two files (head.json and history.jsonl). `advance` first writes the whole step to
draft/commit.next.json, so a crash between the two is finished by `recover` on the next start instead of leaving the
history one line short; a file that is in use makes the step fail as a whole. Pure file operations; no engine, no network."""
import hashlib, json, os, time
from pathlib import Path
from . import safe_files

LOCK = 'WRITER.lock'
OFFSET = 1 << 30  # the lock covers one byte far past the end, so the file itself can always be read and copied


def canonical(v): return json.dumps(v, sort_keys=True, separators=(',', ':'), ensure_ascii=False, allow_nan=False).encode()


class PageLock:
    """Exclusive OS lock on pages/<id>/draft/WRITER.lock, held by whoever may write this page's draft. Released by the
    operating system when the process ends, so it can never go stale."""
    def __init__(self, page_dir): self.p = Path(page_dir) / 'draft' / LOCK; self.f = None
    def acquire(self):
        try: f = safe_files.lock_file(self.p)
        except OSError as ex: raise ValueError('PAGE_DRAFT_NOT_WRITABLE: ' + why(ex)) from None
        for i in range(10):  # a read-only check elsewhere may hold it for an instant
            try: _lock(f, OFFSET); break
            except OSError: time.sleep(.05)
        else:
            f.close(); raise ValueError('PAGE_DRAFT_WRITER_ALREADY_RUNNING: another lettering editor (or artwork replacement) has this page open')
        self.f = f; return self
    def release(self):
        if self.f: self.f.close(); self.f = None
    def __enter__(self): return self.acquire()
    def __exit__(self, *a): self.release()


def _lock(f, offset):
    if os.name == 'nt':
        import msvcrt; f.seek(offset); msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
    else:
        import fcntl; fcntl.flock(f.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)


def held(path, offset=OFFSET):
    """True if another process holds this lock file. Opens it for reading only; a missing file is not held."""
    try: f = open(path, 'rb')
    except OSError: return False
    with f:
        try:
            _lock(f, offset)
            if os.name == 'nt':
                import msvcrt; f.seek(offset); msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1)
            return False
        except OSError: return True


def durable(p, data):
    """Write one file so that a crash or a power loss leaves either the old content or the new, never a part of it."""
    safe_files.put(p, data)


def snapshot(draft, digest, data):
    """Keep one draft state under its own hash. A damaged file of that name is set aside and written again."""
    p = Path(draft) / 'snapshots' / f'{digest}.json'
    if p.exists():
        if p.read_bytes() == data: return p
        safe_files.move(p, p.with_name(f'{digest}.damaged-{time.time_ns()}'))
    durable(p, data); return p


def whole(b):
    """The whole records of a journal's bytes. A torn last line was never one; a last record that only lacks its line end is."""
    cut = b.rfind(b'\n') + 1; tail = b[cut:]
    if tail:
        try:
            if isinstance(json.loads(tail.decode('utf-8')), dict): return b + b'\n'
        except (ValueError, RecursionError): pass
    return b[:cut]


def append(p, line):
    """Add one line to a journal, in one step. A torn last line (power loss) is cut off first."""
    p = Path(p); b = p.read_bytes() if p.exists() else b''; good = whole(b); new = good + line + b'\n'
    try: safe_files.put(p, new)
    except PermissionError:  # a program that only reads it may still stop it from being replaced
        if not p.exists() or p.read_bytes() != b: raise
        cut = min(len(good), len(b)); safe_files.extend(p, cut, new[cut:])


def lines(p):
    """The whole records of a journal. A torn last line is not one."""
    p = Path(p)
    if not p.is_file(): return []
    try: return [json.loads(x) for x in whole(p.read_bytes()).decode('utf-8').split('\n') if x]
    except RecursionError: raise ValueError(f'PROJECT_FILE_DAMAGED: {p.name} is damaged and was left as it is. Keep the folder and restore a backup or an upgrade snapshot into a new folder.') from None


def settled(draft):
    """(head, history bytes, pending) as `recover` would leave them. Reads only."""
    draft = Path(draft); head = json.loads((draft / 'head.json').read_text(encoding='utf-8')); h = draft / 'history.jsonl'; b = h.read_bytes() if h.is_file() else b''; step = draft / 'commit.next.json'
    if not step.is_file(): return head, b, False
    q = read_step(step)
    if q is None or not fits(draft, whole(b), head, *q): return head, b, 'REFUSED'
    target, _, line = q
    if head == target:
        b = whole(b); b = b if b.endswith(line) else b + line
    return head, b, True


def fits(draft, history, head, target, entry, line):
    """A step may only add the one line that the history lacks to lead to the current head, or be one that never began.
    A file that cannot be read right now proves nothing: OSError."""
    try:
        if head != target: return set(target) == set(head) and entry['base_hash'] == head['hash'] and entry['new_hash'] == target['hash'] and target['revision'] == head['revision'] + 1
        if history.endswith(line): return entry['new_hash'] == head['hash']
        rec = [json.loads(x) for x in history.decode('utf-8').split('\n') if x]
        base = rec[-1]['new_hash'] if rec else hashlib.sha256(canonical(json.loads((Path(draft).parent / 'INITIAL_STATE.json').read_text(encoding='utf-8')))).hexdigest().upper()
        return len(rec) == head['revision'] - 1 and entry['new_hash'] == head['hash'] and entry['base_hash'] == base
    except (FileNotFoundError, ValueError, KeyError, TypeError, RecursionError): return False


class NotSaved(ValueError):
    """The edit did not happen; the page is as it was."""


class Waiting(ValueError):
    """An interrupted edit cannot be settled at this moment. Nothing is lost."""


class StateUnknown(Waiting):
    """This edit was interrupted between its files: it is completed or taken back as a whole when they are free."""
    decision_state = 'UNKNOWN'


def why(ex):
    from sandwich_studio import problems
    return problems.explain(ex)


def read_step(step):
    """(head, entry, line) of a step file, or None when it is not one."""
    try: q = json.loads(step.read_bytes().decode('utf-8')); return q['head'], q['entry'], canonical(q['entry']) + b'\n'
    except (ValueError, KeyError, TypeError, RecursionError): return None


def advance(draft, new_head, entry):
    """Commit one draft step: the new head counts only together with its history line. The snapshot named by new_head must
    already be on disk. If the line cannot be written, the head goes back to what it was and the edit did not happen."""
    draft = Path(draft); recover(draft); step = draft / 'commit.next.json'; hp = draft / 'head.json'; h = draft / 'history.jsonl'; text = lambda: whole(h.read_bytes()) if h.is_file() else b''  # an earlier step that failed half way is settled first
    try: old = hp.read_bytes(); was = text(); durable(step, canonical({'head': new_head, 'entry': entry}))
    except OSError as ex: raise NotSaved('EDIT_NOT_SAVED: the page is unchanged and your work is safe. ' + why(ex)) from None
    try: durable(hp, canonical(new_head)); append(h, canonical(entry))
    except (OSError, ValueError) as ex:
        reason = why(ex)
        try:
            if hp.read_bytes() == canonical(new_head) and text() == was + canonical(entry) + b'\n': return  # both are there; only a late complaint of the disk. The note of the step stays and proves it once more
            if text() != was: raise OSError(5, 'history', str(h))
            if hp.read_bytes() != old: durable(hp, old)
            safe_files.remove(step)  # the line was never written: without the head this step is nothing
        except (OSError, ValueError): raise StateUnknown('EDIT_STATE_UNKNOWN: the edit was interrupted between two files. No earlier revision is lost. Close the program that uses the file and open the page again: the edit is then completed or taken back as a whole, and the page shows which. ' + reason) from None
        raise NotSaved('EDIT_NOT_SAVED: the page is unchanged and your work is safe. ' + reason) from None
    try: safe_files.remove(step)
    except OSError: pass  # committed as a whole; only the note of it is left, and the next step removes it


def recover(draft):
    """Finish or drop an interrupted step (call only while holding the page lock). If a file is in use: Waiting, and
    everything stays as it is until the next try."""
    try: return _recover(Path(draft))
    except OSError as ex: raise Waiting('PAGE_HISTORY_WAITING: an interrupted edit of this page must be settled first. No revision is lost. ' + why(ex)) from None


def _recover(draft):
    step = draft / 'commit.next.json'; h = draft / 'history.jsonl'; out = None
    def history(): return h.read_bytes() if h.is_file() else b''
    if step.is_file():
        q = read_step(step)
        if q is None: safe_files.move(step, draft / f'commit.damaged-{time.time_ns()}.json')  # unreadable: keep it aside; the head is what counts
        else:
            target, entry, line = q; head = json.loads((draft / 'head.json').read_text(encoding='utf-8'))
            if not fits(draft, whole(history()), head, target, entry, line): safe_files.move(step, draft / f'commit.refused-{time.time_ns()}.json')  # not the step that led here: it adds nothing
            else:
                out = 'NOT_STARTED'  # the head never moved: the step did not happen
                if head == target:
                    b = history()
                    if not whole(b).endswith(line): append(h, line[:-1])
                    elif not b.endswith(b'\n'): durable(h, whole(b))
                    out = 'COMPLETED'
                safe_files.remove(step)
    b = completed(draft)
    if b is not None: durable(h, b); out = 'COMPLETED'
    return out


def completed(draft):
    """Version 0.3.2 could set aside the genuine step of a page's FIRST edit when a file was in use, and the creator could
    edit on. That step still proves itself: it leads from the page's initial state to where the history begins (or to the
    head, if it was the only edit), and it is the only line missing. Returns the whole history, or None. Reads only."""
    draft = Path(draft); hp = draft / 'head.json'; aside = sorted(draft.glob('commit.refused-*.json')); h = draft / 'history.jsonl'
    if not aside or not hp.is_file() or (draft / 'commit.next.json').exists(): return None
    found = set()
    try:
        head = json.loads(hp.read_text(encoding='utf-8')); b = whole(h.read_bytes() if h.is_file() else b''); rec = [json.loads(x) for x in b.decode('utf-8').split('\n') if x]
        if head['revision'] != len(rec) + 1 or rec and (rec[-1]['new_hash'] != head['hash'] or any(x['new_hash'] != y['base_hash'] for x, y in zip(rec, rec[1:]))): return None
        first = hashlib.sha256(canonical(json.loads((draft.parent / 'INITIAL_STATE.json').read_text(encoding='utf-8')))).hexdigest().upper()
        for f in aside:
            q = read_step(f) if f.is_file() and not f.is_symlink() else None
            if not q: continue
            at, e, line = q; next_ = rec[0]['base_hash'] if rec else head['hash']
            if not (isinstance(at, dict) and isinstance(e, dict) and (rec or at == head) and at['revision'] == 1 and at['undo'] == [first] and at['redo'] == [] and e['base_hash'] == first and e['base_revision'] == 0 and e['new_hash'] == at['hash'] == next_): continue
            for x in (first, next_):
                if hashlib.sha256(canonical(json.loads((draft / 'snapshots' / f'{x}.json').read_text(encoding='utf-8')))).hexdigest().upper() != x: return None
            found.add(line)
    except (FileNotFoundError, ValueError, KeyError, TypeError, AttributeError, IndexError, RecursionError): return None
    return found.pop() + b if len(found) == 1 else None  # two different ones prove nothing


def history(draft):
    """The whole records of a page's history, with the first line that 0.3.2 may have set aside. Reads only."""
    draft = Path(draft); b = completed(draft)
    return lines(draft / 'history.jsonl') if b is None else [json.loads(x) for x in b.decode('utf-8').split('\n') if x]


def used_aside(f):
    """True for a set-aside step whose line has since been completed in the history: nothing is refused any more."""
    try: q = read_step(Path(f)); return q is not None and q[2] in whole((Path(f).parent / 'history.jsonl').read_bytes()).splitlines(True)
    except OSError: return False


def aligned(draft):
    """The history must name exactly the steps that lead to the current head."""
    draft = Path(draft); hp = draft / 'head.json'
    if not hp.is_file(): return True
    head = json.loads(hp.read_text(encoding='utf-8')); h = draft / 'history.jsonl'
    try: rec = lines(h)
    except ValueError: rec = None
    if rec is None: return False
    if any(not isinstance(x, dict) for x in rec): return False
    if head.get('revision') == 0: return not rec and head.get('hash') == hashlib.sha256(canonical(json.loads((draft.parent / 'INITIAL_STATE.json').read_text(encoding='utf-8')))).hexdigest().upper()
    return len(rec) == head.get('revision') and (not rec or rec[-1].get('new_hash') == head.get('hash'))
