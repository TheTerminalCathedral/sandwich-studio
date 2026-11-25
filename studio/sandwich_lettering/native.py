"""One question in a window of this program on the HUMAN's desktop, with the exact thing to decide. The answer comes back
to this process only: nothing is typed, shown in the browser, stored or sent. It is a safeguard against deciding by
command or by a local request. It does not stop a program that runs as the same user and controls windows."""
import ctypes, os, threading, time

TITLE = 'Sandwich Studio - your decision'
BUTTONS = ((1, 'OK'), (2, 'Cancel'))
MUTEX = 'Local\\SandwichStudioDecisionWindow'
ONE = threading.Lock(); LAST_NO = [0.0]


def CREATE():  # 64-bit handles
    k = ctypes.windll.kernel32; k.CreateMutexW.restype = ctypes.c_void_p
    for f in (k.WaitForSingleObject, k.ReleaseMutex, k.CloseHandle): f.argtypes = [ctypes.c_void_p] + ([ctypes.c_uint32] if f is k.WaitForSingleObject else [])


def plain(v, n=80):
    return ''.join(c if c.isprintable() else ' ' for c in str(v))[:n]


def window(text):
    if os.name != 'nt': raise ValueError('DECISION_WINDOW_UNAVAILABLE: this beta can ask on Windows only')
    user, kernel = ctypes.windll.user32, ctypes.windll.kernel32
    user.SetWindowsHookExW.restype = ctypes.c_void_p; user.SetWindowsHookExW.argtypes = [ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint32]; user.CallNextHookEx.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_size_t, ctypes.c_ssize_t]; user.CallNextHookEx.restype = ctypes.c_ssize_t
    user.UnhookWindowsHookEx.argtypes = [ctypes.c_void_p]; user.SetWindowPos.argtypes = [ctypes.c_void_p, ctypes.c_ssize_t] + [ctypes.c_int] * 4 + [ctypes.c_uint]; user.SetDlgItemTextW.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_wchar_p]; kernel.GetCurrentThreadId.restype = ctypes.c_uint32
    kind = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, ctypes.c_int, ctypes.c_size_t, ctypes.c_ssize_t)
    def label(code, w, l):  # Windows writes button names in its own language; this window is in English
        if code == 5:
            for i, name in BUTTONS: user.SetDlgItemTextW(w, i, name)
            user.SetWindowPos(w, -1, 0, 0, 0, 0, 0x13)  # topmost, not moved, not activated again
        return user.CallNextHookEx(None, code, w, l)
    proc = kind(label); hook = user.SetWindowsHookExW(5, ctypes.cast(proc, ctypes.c_void_p), None, kernel.GetCurrentThreadId())
    # OK/Cancel (no letter key answers it), Cancel is the default, topmost and in front, closes itself after two minutes
    try: return user.MessageBoxTimeoutW(None, text, TITLE, 0x1 | 0x20 | 0x100 | 0x10000 | 0x40000 | 0x1000, 0, 120000) == 1
    finally:
        if hook: user.UnhookWindowsHookEx(hook)


def confirm(lines):
    if not ONE.acquire(blocking=False): raise ValueError('DECISION_WINDOW_ALREADY_OPEN: answer the window "' + TITLE + '" first')
    only = None
    try:
        if os.name == 'nt':  # one window on this desktop, also across the Studio and its editor
            CREATE(); only = ctypes.windll.kernel32.CreateMutexW(None, False, MUTEX)
            if ctypes.windll.kernel32.WaitForSingleObject(only, 0) not in (0, 0x80): raise ValueError('DECISION_WINDOW_ALREADY_OPEN: answer the window "' + TITLE + '" first')
        if time.time() - LAST_NO[0] < 2: raise ValueError('DECISION_WINDOW_JUST_CLOSED: wait a moment')
        ok = window('\n'.join(lines + ['', 'Press OK only if you asked for this yourself, just now, in your browser. Otherwise press Cancel.']))
        if not ok: LAST_NO[0] = time.time(); raise ValueError('NOT_CONFIRMED_BY_HUMAN: nothing was decided')
    finally:
        if only: ctypes.windll.kernel32.ReleaseMutex(only); ctypes.windll.kernel32.CloseHandle(only)
        ONE.release()
