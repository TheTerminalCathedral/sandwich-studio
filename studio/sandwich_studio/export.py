"""Export the comic or some of its pages for reading, sharing or printing elsewhere. It reads the project and writes only into a
new folder in "Sandwich exports" beside the comic; it changes nothing the HUMAN made: no page, decision, artwork or history
(reading a page's approval may finish an interrupted approval copy, exactly as opening the comic does).

Every page comes from an image the Studio already rendered and checked, at the rendering resolution (400 dpi, the US comic
page of 6.625 x 10.25 in with 0.125 in bleed):
- current: the saved preview of the working draft (COMPOSITE_400DPI.png, or ART_LAYER_400DPI.png without lettering);
- SELECTED: the approved copy (selected/<page>.png), or the art layer of that version;
- FINAL: the final copy (final/<page>.png), or the art layer of that version.
A page that has no image of what was asked for is reported as missing and left out: a lettered page is never replaced by
the bare artwork, and an older preview is used only for current pages, named as such. Creative findings never stop an
export. Files are re-encoded from their pixels, so nothing but the picture (and its colour profile and resolution) goes
into a reader's file. A PDF here is an ordinary digital PDF: it is not checked for print production."""
import hashlib, io, json, os, re, time, zipfile
from pathlib import Path
from PIL import Image
from sandwich_lettering import export_store
from . import numbering
from .workspace import need
from sandwich_lettering.english import said

FORMATS = ('PDF', 'CBZ', 'PNG', 'JPEG')
VERSIONS = ('CURRENT', 'SELECTED', 'FINAL')
DPI = 400
FOLDER = 'Sandwich exports'


def _sha(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest().upper()


def _receipt_file(d, state, name):
    """(file, SHA-256) of a complete saved preview of exactly this state, or None. The bytes are checked again when exported."""
    r = export_store.complete(d, state) if d is not None else None
    return (d / name, r['files'][name].upper()) if r and isinstance(r['files'].get(name), str) else None


def pages_in_order(w):
    """(book number or None, page id or None, title) in reading order: the appointed numbering first, then pages without a
    number in project order. A number reserved for a page that is not made yet is listed, so that it is not missed."""
    nums = numbering.numbers(w); ids = list(w.page_ids()); out = []
    for p in sorted(ids, key=lambda p: (nums.get(p) is None, nums.get(p) or 0, w.config['pages'][p]['order'])): out.append((nums.get(p), p, w.config['pages'][p]['title']))
    for p, n in nums.items():
        if p not in w.config['pages']: out.append((n, None, f'(reserved: {p})'))
    return sorted(out, key=lambda x: (x[0] is None, x[0] or 0))


def parse_range(text, count):
    """'3-5, 8' -> {3, 4, 5, 8}: positions in reading order, from 1."""
    if not text or not str(text).strip(): return None
    out = set()
    for part in str(text).split(','):
        m = re.fullmatch(r'\s*(\d{1,4})\s*(?:-\s*(\d{1,4})\s*)?', part); need(m is not None, 'EXPORT_RANGE_INVALID: use numbers and ranges such as 1-4, 7')
        a, b = int(m.group(1)), int(m.group(2) or m.group(1)); need(1 <= a <= b <= count, f'EXPORT_RANGE_INVALID: the book has {count} page(s)'); out |= set(range(a, b + 1))
    return out


def source(w, A, page, version, lettering):
    """(path, note) of the image for this page, or (None, why it is missing)."""
    d = w.page_dir(page) / 'exports'
    if version == 'CURRENT':
        pg = w.page(page); head = pg['lettering']['head']; saved = [r for r in pg['saved_revisions'] if r['verified']]
        if not saved: return None, 'No lettering is saved with a preview yet: open it in the lettering editor and save a preview.'
        now = next((r for r in reversed(saved) if head and r['state_hash'] == head['hash']), None); r = now or saved[-1]
        f = _receipt_file(export_store.locate(d, r['state_hash']), r['state_hash'], 'COMPOSITE_400DPI.png' if lettering else 'ART_LAYER_400DPI.png')
        if f is None: return None, 'Its saved preview is incomplete or was changed: save the preview again.'
        return f, None if now else f"The latest saved preview (revision {r['head_revision']}); newer edits have no preview yet."
    st = A.status(page); fin = A.final_status(page)
    if version == 'SELECTED':
        if st['status'] != 'HUMAN_REVIEW_APPROVED': return None, 'This page is not approved (SELECTED).'
        if lettering:
            if not st.get('selected_copy_intact'): return None, 'Its approved copy is missing or was changed.'
            f = w.root / 'selected' / f'{page}.png'; return (f, _sha(f)), None
        state = st.get('approved_state_hash')
    else:
        if fin['status'] != 'FINAL_APPOINTED': return None, 'This page is not FINAL.'
        if lettering:
            if not fin.get('final_copy_intact'): return None, 'Its final copy is missing or was changed.'
            f = w.root / 'final' / f'{page}.png'; return (f, _sha(f)), None
        state = fin.get('state_hash')
    f = _receipt_file(export_store.locate(d, state), state, 'ART_LAYER_400DPI.png') if state else None
    return (f, None) if f else (None, 'The artwork layer of that version is not available.')


def plan(w, A, version='CURRENT', lettering=True, pages=None, positions=None):
    """What would be exported: every page in reading order with its image or why it is missing. Reads only."""
    need(version in VERSIONS, 'EXPORT_VERSION_INVALID: ' + ', '.join(VERSIONS)); book = pages_in_order(w); rows = []
    want = parse_range(positions, len(book)); chosen = set(pages) if pages else None
    for k, (n, p, title) in enumerate(book, 1):
        if want is not None and k not in want: continue
        if chosen is not None and p not in chosen: continue
        row = {'position': k, 'book_page': n, 'page': p, 'title': title}
        if p is None: row.update(missing='There is no page for this number yet.')
        else:
            try: f, note = source(w, A, p, version, lettering); row.update(**({'file': str(f[0].relative_to(w.root).as_posix()), 'sha256': f[1]} if f else {}), **({'note': note} if f and note else {}), **({'missing': note} if not f else {}))
            except (OSError, ValueError, KeyError, TypeError) as ex: row.update(missing='This page cannot be read now: ' + said(ex)[:160])
        rows.append(row)
    return {'version': version, 'lettering': lettering, 'pages': rows, 'ready': sum('file' in r for r in rows), 'missing': sum('missing' in r for r in rows),
            'note': 'Each page is taken from an image the Studio already rendered and checked, at 400 dpi. A missing page is left out and listed; nothing is put in its place.'}


def _slug(t): return re.sub(r'[^A-Za-z0-9 ._-]+', '', str(t)).strip().replace('  ', ' ')[:60].rstrip(' .') or 'page'


def _picture(path, sha, bleed, flat):
    """The page as a clean image: pixels, colour profile and resolution only; without the bleed if asked. The bytes decoded
    are the bytes checked: a file that changed since the plan is refused."""
    data = Path(path).read_bytes(); need(hashlib.sha256(data).hexdigest().upper() == sha, 'EXPORT_SOURCE_CHANGED: a page image changed while exporting; export again')
    with Image.open(io.BytesIO(data)) as im:
        im.load(); icc = im.info.get('icc_profile'); im = im.copy()
    im.info = {}  # no text, XMP or other chunks travel along
    if not bleed:  # the bleed is 9 pt of the 495 x 756 pt page on every side
        bx, by = round(im.size[0] * 9 / 495), round(im.size[1] * 9 / 756); im = im.crop((bx, by, im.size[0] - bx, im.size[1] - by))
    if flat and im.mode != 'RGB':
        bg = Image.new('RGB', im.size, (255, 255, 255)); bg.paste(im, mask=im.getchannel('A') if 'A' in im.getbands() else None); im = bg
    return im, icc


def new_folder(home, comic):
    base = Path(home) / FOLDER; base.mkdir(exist_ok=True); stem = f"{_slug(comic)} {time.strftime('%Y-%m-%d %H%M')}"
    for n in range(1, 1000):
        d = base / (stem if n == 1 else f'{stem} ({n})')
        if not d.exists(): d.mkdir(); return d  # never an existing export
    raise ValueError('EXPORT_FOLDER_UNAVAILABLE')


class PdfWriter:
    """A plain PDF, one page per picture, written as it goes: each picture is embedded once, as JPEG (DCTDecode), on a page
    of its own size at 400 dpi. Nothing but the pictures and the title goes in."""
    def __init__(self, path, title):
        self.f = open(path, 'xb'); self.offsets = {}; self.kids = []; self.n = 3  # 1 catalog, 2 pages, 3 info: written last
        self.f.write(b'%PDF-1.4\n%\xe2\xe3\xcf\xd3\n'); self.title = title

    def obj(self, num, body):
        self.offsets[num] = self.f.tell(); self.f.write(b'%d 0 obj\n' % num + body + b'\nendobj\n')

    def page(self, jpeg, size):
        w, h = size; wpt, hpt = w * 72 / DPI, h * 72 / DPI; img, content, page = self.n + 1, self.n + 2, self.n + 3; self.n += 3
        self.obj(img, b'<< /Type /XObject /Subtype /Image /Width %d /Height %d /ColorSpace /DeviceRGB /BitsPerComponent 8 /Filter /DCTDecode /Length %d >>\nstream\n' % (w, h, len(jpeg)) + jpeg + b'\nendstream')
        c = b'q %.4f 0 0 %.4f 0 0 cm /P Do Q' % (wpt, hpt); self.obj(content, b'<< /Length %d >>\nstream\n' % len(c) + c + b'\nendstream')
        self.obj(page, b'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 %.4f %.4f] /Resources << /XObject << /P %d 0 R >> >> /Contents %d 0 R >>' % (wpt, hpt, img, content)); self.kids.append(page)

    def close(self):
        self.obj(1, b'<< /Type /Catalog /Pages 2 0 R >>'); self.obj(2, b'<< /Type /Pages /Kids [%s] /Count %d >>' % (b' '.join(b'%d 0 R' % k for k in self.kids), len(self.kids)))
        self.obj(3, b'<< /Title <FEFF%s> /Producer (Sandwich Studio) >>' % self.title.encode('utf-16-be').hex().upper().encode())
        x = self.f.tell(); self.f.write(b'xref\n0 %d\n0000000000 65535 f \n' % (self.n + 1) + b''.join(b'%010d 00000 n \n' % self.offsets[k] for k in range(1, self.n + 1)))
        self.f.write(b'trailer\n<< /Size %d /Root 1 0 R /Info 3 0 R >>\nstartxref\n%d\n%%%%EOF\n' % (self.n + 1, x)); self.f.close()


def make(w, A, home, fmt, version='CURRENT', lettering=True, pages=None, positions=None, bleed=False, quality=92, step=lambda s: None):
    need(fmt in FORMATS, 'EXPORT_FORMAT_INVALID: ' + ', '.join(FORMATS)); need(isinstance(quality, int) and 60 <= quality <= 100, 'EXPORT_QUALITY_INVALID: 60 to 100')
    p = plan(w, A, version, lettering, pages, positions); rows = [r for r in p['pages'] if 'file' in r]
    first = next((r['missing'] for r in p['pages'] if 'missing' in r), '')
    need(rows, 'EXPORT_NOTHING_TO_EXPORT: none of the chosen pages has an image of what you asked for' + (f' ({first})' if first else ''))
    comic = w.studio.get('display_name') or w.config['project_id']; title = _slug(comic); out = new_folder(home, comic); ext = 'jpg' if fmt == 'JPEG' else 'png'; names = []
    pdf = cbz = None
    try:
        pdf = PdfWriter(out / f'{title}.pdf', comic) if fmt == 'PDF' else None; cbz = zipfile.ZipFile(out / f'{title}.cbz', 'x', zipfile.ZIP_STORED) if fmt == 'CBZ' else None
        for k, r in enumerate(rows, 1):
            step(f'Page {k} of {len(rows)}'); im, icc = _picture(w.root / r['file'], r['sha256'], bleed, flat=fmt in ('JPEG', 'PDF')); buf = io.BytesIO(); kw = {'dpi': (DPI, DPI), **({'icc_profile': icc} if icc else {})}
            if fmt in ('JPEG', 'PDF'): im.save(buf, 'JPEG', quality=quality, subsampling=0, **kw)
            else: im.save(buf, 'PNG', **kw)
            name = f"{k:03d} {_slug(r['title'])}.{ext}"
            if pdf: pdf.page(buf.getvalue(), im.size)
            elif cbz: cbz.writestr(name, buf.getvalue())
            else: (out / name).write_bytes(buf.getvalue()); names.append(name)
            im.close()
        if pdf: step('Finishing the PDF'); pdf.close(); pdf = None; names = [f'{title}.pdf']
        if cbz: cbz.close(); cbz = None; names = [f'{title}.cbz']
        if fmt in ('PNG', 'JPEG'):
            step('Packing a ZIP to download'); z = f'{title} {fmt}.zip'
            with zipfile.ZipFile(out / z, 'x', zipfile.ZIP_STORED) as zz:
                for name in names: zz.write(out / name, name)
            names.append(z)
    except BaseException:
        for x in (pdf and pdf.f, cbz):
            try: x and x.close()
            except Exception: pass
        for x in out.iterdir(): x.unlink()
        out.rmdir(); raise
    return {'folder': out.name, 'where': FOLDER, 'files': names, 'download': names[-1], 'pages': len(rows), 'missing': [r for r in p['pages'] if 'missing' in r],
            'notes': [r for r in p['pages'] if r.get('note')], 'format': fmt, 'version': version, 'lettering': lettering, 'bleed': bleed,
            'print_note': 'An ordinary digital file at 400 dpi. It is not checked for print production; ask your printer what they need.'}


def export_file(home, folder, name):
    """A file of an export, for the browser to download: only inside "Sandwich exports", never a link."""
    base = (Path(home) / FOLDER).resolve(); need(re.fullmatch(r'[A-Za-z0-9 ._()-]{1,120}', folder or '') is not None and re.fullmatch(r'[A-Za-z0-9 ._()-]{1,140}', name or '') is not None, 'EXPORT_FILE_INVALID')
    f = (base / folder / name).resolve(); need(f.is_relative_to(base) and f.is_file(), 'EXPORT_FILE_NOT_FOUND'); return f
