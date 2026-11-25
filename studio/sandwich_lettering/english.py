"""Messages in English on every computer. Windows describes its own errors in the language of the installation; the
Studio is an English product, so it names the common ones itself and gives the number of the others."""
import re

KNOWN = {2: 'the file was not found', 3: 'the folder was not found', 5: 'access was denied', 13: 'the data is not valid', 17: 'the file is on another drive', 19: 'the disk is write-protected', 21: 'the drive is not ready',
         32: 'another program is using the file', 33: 'another program has locked part of the file', 39: 'the disk is full', 53: 'the network location was not found', 80: 'the file already exists', 87: 'the request was not valid', 112: 'the disk is full',
         123: 'the file name is not valid', 145: 'the folder is not empty', 183: 'the file already exists', 193: 'the file is not a program Windows can run', 206: 'the path is too long', 216: 'the program is not compatible with this version of Windows', 225: 'security software stopped the file', 267: 'the folder name is not valid',
         740: 'the program needs administrator rights', 1224: 'another program is using the file', 1314: 'a required permission is missing', 1392: 'the file or folder is damaged', 10013: 'access to the port is not allowed', 10048: 'the port is already in use', 10049: 'the address is not available', 10054: 'the connection was closed by the other side', 10060: 'the connection timed out', 10061: 'nothing is listening on the port'}


def system(n): return KNOWN.get(n, 'Windows reported a problem') + f' (Windows error {n})'


def english(text):
    """Replace a Windows error text in any language by an English one; everything else is returned as it is."""
    return re.sub(r"\[WinError (\d+)\] (?:(?!: ['\"]|\n).)*", lambda m: system(int(m.group(1))), str(text))


def said(ex):
    """An exception in English."""
    import json
    if isinstance(ex, (json.JSONDecodeError, UnicodeDecodeError)): return 'NOT_READABLE: a file or an answer is cut off or damaged. If it is a project file, restore it from a backup or from the last upgrade snapshot.'
    if isinstance(ex, KeyError): return 'VALUE_MISSING: ' + str(ex.args[0] if ex.args else 'a value')[:60]
    if isinstance(ex, FileNotFoundError) and ex.filename: return 'FILE_MISSING: ' + (re.split(r'[\\\\/]', str(ex.filename))[-1]) + ' is missing'
    if isinstance(ex, ImportError): return 'PROGRAM_PART_MISSING: ' + (ex.name or 'a program part') + ' could not be loaded; install the program again'
    if isinstance(ex, PermissionError) and isinstance(ex.filename, str) and not getattr(ex, 'winerror', None): return 'FILE_NOT_USABLE: ' + re.split(r'[\\\\/]', ex.filename)[-1] + ' is in use by another program, or access was denied'
    if type(ex).__module__ == 'shutil' and ex.args and isinstance(ex.args[0], list): return 'FILES_NOT_COPIED: ' + ', '.join(sorted({re.split(r'[\\\\/]', str(x[0]))[-1] for x in ex.args[0]})[:5]) + ' could not be copied'
    n = getattr(ex, 'winerror', None)
    if isinstance(ex, OSError) and not n and isinstance(ex.filename, str): return 'FILE_NOT_USABLE: ' + re.split(r'[\\\\/]', ex.filename)[-1] + ' could not be used (' + english(ex.strerror or type(ex).__name__) + ')'
    if isinstance(ex, OSError) and n: name = re.split(r'[\\\\/]', str(ex.filename))[-1] if isinstance(ex.filename, str) else None; return system(n) + (f': {name}' if name else '')
    return english(str(ex))


def request_body(data):
    """The JSON object of a request. A bad request says nothing about the project."""
    import json
    try: q = json.loads(data.decode('utf-8'))
    except ValueError: raise ValueError('REQUEST_INVALID: the request was not readable')
    if not isinstance(q, dict): raise ValueError('REQUEST_INVALID: the request was not readable')
    return q
