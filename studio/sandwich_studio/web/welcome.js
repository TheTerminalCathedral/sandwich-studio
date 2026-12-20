'use strict';
const $ = s => document.querySelector(s);
function el(tag, attrs, ...kids) {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) { if (k === 'on') for (const [n, f] of Object.entries(v)) e.addEventListener(n, f); else if (v !== false && v != null) e.setAttribute(k, v === true ? '' : v); }
  for (const k of kids.flat()) if (k != null) e.append(typeof k === 'string' ? document.createTextNode(k) : k);
  return e;
}
async function get(p) { const r = await fetch(p); const j = await r.json(); if (!r.ok) throw j; return j; }
async function post(p, body) {
  const r = await fetch(p, {method: 'POST', headers: {'Content-Type': 'application/json', 'X-Session': window.STUDIO_SESSION}, body: JSON.stringify(body || {})});
  const j = await r.json(); if (!r.ok) throw j; return j;
}
function words(e) { const t = String((e && e.error) || e || 'Something went wrong'); const i = t.indexOf(': '); return i > 0 && /^[A-Z_]+$/.test(t.slice(0, i)) ? t.slice(i + 2) : t; }
function tell(e) { $('#msg').replaceChildren(el('p', {class: 'bad'}, words(e)), el('details', {class: 'more'}, el('summary', {}, 'Technical details'), el('pre', {}, String((e && e.error) || e)))); }
function note(t, cls) { $('#msg').replaceChildren(el('p', {class: cls || 'ok'}, t)); }
let INFO = null;

async function opening(folder, path) {
  try {
    await post('/human/open', path ? {path} : {folder});
    $('#panel').replaceChildren(el('div', {class: 'card'}, el('h3', {}, 'Opening your comic'), el('p', {}, 'Sandwich Studio now opens "' + folder + '" in your browser. You can close this tab.')));
    note('');
  } catch (e) { tell(e); }
}

function created(r, what) {
  $('#panel').replaceChildren(el('div', {class: 'card'}, el('h3', {}, what), el('p', {}, r.name + ' (folder "' + r.folder + '")'),
    el('div', {class: 'row'}, el('button', {class: 'primary', on: {click: () => opening(r.folder)}}, 'Open it'))));
  note('');
}

function newComic() {
  const name = el('input', {type: 'text', id: 'comic-name', maxlength: '120', placeholder: 'The name of your comic', 'aria-label': 'The name of your comic'});
  const go = el('button', {class: 'primary', on: {click: async () => {
    go.disabled = true; try { created(await post('/human/create', {name: name.value}), 'Your new comic is ready'); } catch (e) { tell(e); } finally { go.disabled = false; }
  }}}, 'Create');
  $('#panel').replaceChildren(el('div', {class: 'card'}, el('h3', {}, 'Create a new comic'),
    el('p', {}, 'A new folder is made for it next to the Sandwich Studio program. You can change the name later. Its story, style and look are yours: the Studio brings no characters, genre or style of its own. Pages in this beta have one format, US comic book (6.625 × 10.25 in, previews at 400 dpi).'), el('div', {class: 'row'}, name, go)));
  note(''); name.focus();
}

function summary(r) {
  const rows = [['What', r.kind === 'backup' ? 'A Sandwich Studio backup' : 'A comic folder'], ['Comic', r.name + ' (' + r.project_id + ')']];
  if (r.made_by_version) rows.push(['Made with Sandwich Studio', r.made_by_version]);
  if (r.pages != null) rows.push(['Pages', String(Array.isArray(r.pages) ? r.pages.length : r.pages)]);
  if (r.selected != null) rows.push(['Pages you approved (SELECTED)', String(r.selected)]);
  if (r.final != null) rows.push(['FINAL pages', String(r.final)]);
  return el('table', {}, rows.map(([a, b]) => el('tr', {}, el('th', {}, a), el('td', {}, b))));
}

function existing() {
  const counts = {};
  for (const c of (INFO.comics || [])) { const k = String(c.name || '').trim().toLowerCase(); counts[k] = (counts[k] || 0) + 1; }
  let firstOpen = null;
  const list = (INFO.comics || []).map(c => {
    const dup = counts[String(c.name || '').trim().toLowerCase()] > 1;
    const meta = dup ? 'Folder "' + c.folder + '" · ID ' + c.project_id : 'Folder "' + c.folder + '"';
    const label = dup ? 'Open ' + c.name + ' (folder ' + c.folder + ', ID ' + c.project_id + ')' : 'Open ' + c.name + ' (folder ' + c.folder + ')';
    const btn = el('button', {class: 'primary', 'aria-label': label, on: {click: () => opening(c.folder)}}, 'Open');
    if (!firstOpen) firstOpen = btn;
    return el('div', {class: 'card'}, el('h3', {}, c.name), el('p', {class: 'muted'}, meta), btn);
  });
  const path = el('input', {type: 'text', id: 'import-path', placeholder: 'D:\\Comics\\My comic', 'aria-label': 'The folder of your comic, or a backup file'});
  const out = el('div', {});
  const check = el('button', {on: {click: async () => {
    check.disabled = true;
    try {
      const checked = path.value; const r = await post('/human/inspect', {path: checked}); path.readOnly = true;
      if (r.action === 'open') { out.replaceChildren(el('div', {class: 'card'}, summary(r), el('p', {}, 'This comic is already in your Sandwich Studio folder.'), el('button', {class: 'primary', on: {click: () => opening(r.folder)}}, 'Open it'))); note(''); return; }
      const folder = el('input', {type: 'text', value: r.suggested_folder || '', 'aria-label': 'Folder name for the copy'});
      const same = (r.same_id_in_home || []).length > 0;
      const both = el('input', {type: 'checkbox', id: 'keep-both'});
      const go = el('button', {class: 'primary', on: {click: async () => {
        go.disabled = true; try { created(await post('/human/import', {path: checked, folder: folder.value, keep_both: both.checked}), 'Your comic is ready'); } catch (e) { tell(e); } finally { go.disabled = false; }
      }}}, r.kind === 'backup' ? 'Restore it' : 'Copy it in');
      out.replaceChildren(el('div', {class: 'card'}, summary(r), el('p', {}, r.note || ''),
        el('p', {}, 'New folder name: ', folder),
        same ? el('p', {class: 'warn'}, 'A comic with the same identity is already here: ' + r.same_id_in_home.map(c => '"' + c.folder + '"').join(', ') + '. They are never merged. ', el('label', {}, both, ' Keep both, as separate comics')) : null,
        el('div', {class: 'row'}, r.can_open_here ? el('button', {on: {click: () => opening(r.name, checked)}}, 'Open it where it is') : null, el('button', {on: {click: existing}}, 'Check another'), go)));
      note('');
    } catch (e) { tell(e); } finally { check.disabled = false; }
  }}}, 'Check');
  $('#panel').replaceChildren(
    list.length ? el('div', {role: 'region', 'aria-label': 'Your comics'}, el('h3', {}, 'Your comics'), list) : null,
    el('div', {class: 'card'}, el('h3', {}, 'From another place, or from a backup'),
      el('p', {}, 'Paste the folder of your comic, or a Sandwich Studio backup (.zip). In Explorer: right-click it, then "Copy as path". The original is only read.'),
    el('p', {class: 'muted', id: 'accepted-inputs'}, 'Two things can be opened here: a Sandwich Studio comic folder (it holds a file named sandwich-project.json) or a Sandwich Studio backup (.zip). A folder of comic material made with other programs is not one of them: create a new comic instead, then bring in your story with a story handoff (STORY-HANDOFF.md) and your artwork with New page under Pages.'),
      el('div', {class: 'row'}, path, check), out));
  note('');
  if (firstOpen) firstOpen.focus();
}

(async () => {
  try { INFO = await get('/api/welcome'); $('#version').textContent = 'Version ' + INFO.version + (INFO.program_verified ? '' : ' (development copy)'); }
  catch (e) { tell(e); }
  $('#choose-new').addEventListener('click', newComic);
  $('#choose-existing').addEventListener('click', existing);
  if (INFO && INFO.comics && INFO.comics.length) existing();
})();
