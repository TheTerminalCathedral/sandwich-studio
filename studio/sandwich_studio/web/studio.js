'use strict';
const WHY = {
  "STALE_APPROVAL_STATE_RELOAD": "A decision on this page was recorded in the meantime. Press Refresh and look again.",
  "STALE_FINAL_STATE_RELOAD": "A FINAL decision was recorded in the meantime. Press Refresh and look again.",
  "DRAFT_CHANGED_REVIEW_NEW_VERSION": "The draft has changed since this version was prepared. Save a preview and prepare a new review version.",
  "TECHNICAL_BLOCKERS_REMAIN": "The page has a technical problem: it uses something this version cannot draw. Open it in the lettering editor first.",
  "EXPLICIT_PAGE_APPROVAL_REQUIRED": "The approval was not confirmed.",
  "VISUAL_FINDINGS_ACKNOWLEDGMENT_REQUIRED": "Tick that you have checked the findings first.",
  "STORY_CONSEQUENCES_NOT_ACKNOWLEDGED": "Tick that you have read the differences and the consequences first.",
  "STALE_STORY_APPOINTMENT_RELOAD": "Another story source was appointed in the meantime. Open Story again.",
  "STALE_WORK_ORDER_SOURCE": "The story or page has changed since this work order was prepared. Prepare a new one.",
  "STALE_WORK_ORDER_RELOAD": "This work order has changed. Open Work orders again.",
  "AUTHORIZE_PHRASE_REQUIRED": "Type the shown words exactly to authorize.",
  "ACCEPT_PHRASE_REQUIRED": "Type the shown words exactly to accept.",
  "STORY_CONFIRMATION_PHRASE_REQUIRED": "Type the shown words exactly to appoint the story.",
  "DECISION_RELOAD": "This request has changed. Open Decisions again.",
  "LOOK_AT_IT_FIRST": "Look at it and tick the box first.",
  "DECISION_IS_STALE": "What you were asked has changed since. The assistant can ask again.",
  "NOT_CONFIRMED_BY_HUMAN": "You did not press OK in the decision window.",
  "FINAL_RECORD_FIELDS_REQUIRED": "Fill in the fields or leave them empty.",
  "STATE_CONFLICT_STALE_WRITE": "This page changed since you opened it. Reload the latest version before saving your edit.",
  "COMPONENT_LOCKED": "This property is locked.",
  "HISTORY_EMPTY": "There is nothing more to undo or redo.",
  "COMPACT_PROPOSAL_STALE": "The draft has changed. Calculate a new proposal.",
  "STALE_DRAFT_HASH": "The saved draft does not match its record. Reload; if the problem persists, restore a backup.",
  "PAGE_DRAFT_WRITER_ALREADY_RUNNING": "Another lettering editor has this page open. Close it first.",
  "SAVE_CHECKPOINT_FIRST": "The latest edits have no preview yet. Open the lettering editor and press “Save checkpoint + preview”.",
  "EXPORT_VERSION_MISMATCH": "The latest edits have no preview yet. Open the lettering editor and press “Save checkpoint + preview”.",
  "SAVED_PREVIEW_INCOMPLETE": "The last preview was not saved completely. Open the lettering editor and press “Save checkpoint + preview”.",
  "EXPORT_HASH_MISMATCH": "The last preview is damaged. Open the lettering editor and press “Save checkpoint + preview”.",
  "NO_LETTERING_DRAFT": "This page has no lettering yet. Open it in the lettering editor.",
  "STALE_ART_OR_REGISTRATION": "The artwork file of this page is missing or was changed outside the Studio.",
  "CLOSE_THE_LETTERING_EDITOR_FIRST": "Close the lettering editor first. Every edit in it is already saved.",
  "DECISION_WINDOW_ALREADY_OPEN": "A decision window is already open on your desktop. Answer that one first.",
  "DECISION_WINDOW_JUST_CLOSED": "The decision window was just closed. Wait a moment and try again.",
  "PROJECT_FILE_LOCKED": "Another program is using a file of this comic. Close that program and try again. Nothing was lost.",
  "REVIEW_VERSION_BYTES_CHANGED": "A file of this review version was changed or damaged, so this page cannot be reviewed now. It may be the version you approved earlier. Nothing was decided. Restore a backup or an upgrade snapshot into a new folder.",
  "REVIEW_CONTENT_IDENTITY_FAILED": "A review version of this page does not match its record, so this page cannot be reviewed now. Nothing was decided. Restore a backup or an upgrade snapshot into a new folder.",
  "STUDIO_IS_CLOSING": "Sandwich Studio is closing.",
  "NOT_THE_ACTIVE_VERSION": "This is not the version you chose as active. Close it and start Sandwich Studio again.",
  "PROGRAM_CHANGED": "The program files differ from their release. Unpack Sandwich Studio again in a new folder."
};
const code = m => { const c = String(m).split(/[:\s]/)[0]; return /^[A-Z][A-Z0-9_]{3,}$/.test(c) ? c : null; };
const why = m => { const c = code(m); if (!c) return String(m); if (WHY[c]) return WHY[c]; const rest = String(m).slice(c.length).replace(/^[:\s]+/, ''); return rest ? rest[0].toUpperCase() + rest.slice(1) : c.toLowerCase().replace(/_/g, ' ') + '.'; };
const problem = m => Object.assign(new Error(why(m)), {technical: String(m)});  // plain words to read; the exact error stays available
const $ = s => document.querySelector(s);
const el = (tag, attrs = {}, ...kids) => { const e = document.createElement(tag); for (const [k, v] of Object.entries(attrs)) { if (v === null || v === undefined || v === false) continue; if (k === 'class') e.className = v; else if (k.startsWith('on')) e.addEventListener(k.slice(2), v); else e.setAttribute(k, v); } for (const k of kids) e.append(k instanceof Node ? k : document.createTextNode(String(k ?? ''))); return e; };
const get = async p => { const r = await fetch(p, {cache: 'no-store'}); const j = await r.json(); if (!r.ok) throw problem(j.error || r.status); return j; };
const post = async (p, body) => { const r = await fetch(p, {method: 'POST', headers: {'Content-Type': 'application/json', 'X-Session': window.STUDIO_SESSION}, body: JSON.stringify(body)}); const j = await r.json(); if (!r.ok) throw Object.assign(problem(j.error || r.status), {decision: j.decision_state}); return j; };
// A decision is confirmed in a small window that the Studio opens on this desktop; the request waits for the answer.
const ASKS = p => p === '/human/story' || p === '/human/decision' || p === '/human/decisions' || p === '/human/decide' || p === '/human/pages-approve';
const human = async (p, body) => { const asks = ASKS(p) || (p === '/human/page-review' && body.operation !== 'PREPARE_PAGE_REVIEW') || (p === '/human/work-order' && !['PREPARE', 'PREPARE_BATCH', 'PREPARE_FOLLOWUP'].includes(body.operation)); if (asks) $('#confirm-note').hidden = false;
  try { return await post(p, body); } finally { if (asks) $('#confirm-note').hidden = true; } };
window.name = window.name || 'sandwich-studio';  // the lettering editor links back to this tab
const more = (label, ...kids) => el('details', {class: 'more', 'data-more': label}, el('summary', {}, label), ...kids);
// An error in plain words, with the exact technical text one click away.
const tell = (box, e, before = '', after = '') => { box.className = 'bad'; box.setAttribute('role', 'alert'); box.replaceChildren(before + e.message + after, e.technical && e.technical !== e.message ? more('Technical details', el('div', {class: 'mono technical'}, e.technical)) : ''); };
// ---- Notices, and work in progress (issue #52): acknowledged at once, never started twice, finished or failed in plain words ----
// Nothing here invents progress: a task shows its name, the step the Studio is in and how long it has been running, until the Studio answers.
function notice(text, kind = 'muted', action) {
  const t = el('div', {class: 'toast ' + kind, role: kind === 'bad' ? 'alert' : 'status'}, el('span', {}, text), action || '', el('button', {class: 'ghost icon', 'aria-label': 'Close this notice', onclick: () => t.remove()}, '×'));
  $('#toasts').append(t); if (kind === 'bad') return t;  // a problem stays until you close it
  let held = false; t.addEventListener('mouseenter', () => { held = true; }); t.addEventListener('focusin', () => { held = true; });
  const gone = () => { if (held) { held = false; setTimeout(gone, 7000); } else t.remove(); }; setTimeout(gone, 9000); return t;
}
const RUNNING = new Map();
function activity() {
  const box = $('#activity'), now = Date.now(); box.hidden = !RUNNING.size;
  box.replaceChildren(...[...RUNNING.values()].map(t => el('span', {class: 'act', 'data-task': t.key}, el('span', {class: 'spin', 'aria-hidden': 'true'}), el('b', {}, t.label), ` · ${t.stage} · ${Math.round((now - t.at) / 1000)} s`)));
}
setInterval(() => { if (RUNNING.size) activity(); }, 1000);
async function task(key, label, fn, {button, stage} = {}) {
  if (RUNNING.has(key)) { notice(`${label} is already running. It is not started twice.`); return null; }
  const t = {key, label, stage: stage || 'Working', at: Date.now()}; RUNNING.set(key, t); activity();
  if (button) { button.disabled = true; button.setAttribute('aria-busy', 'true'); }
  $('#announce').textContent = `${label}: started.`;
  try { const r = await fn(s => { t.stage = s; activity(); }); $('#announce').textContent = `${label}: finished.`; return r; }
  catch (e) { $('#announce').textContent = `${label}: not done. ${e.message}`; throw e; }
  finally { RUNNING.delete(key); activity(); if (button) { button.disabled = false; button.removeAttribute('aria-busy'); } }
}
const OP_WORDS = {PAGE_LETTERING_REVIEW_NOTES: 'Notes on the lettering of a page', ARTWORK_CANDIDATE_FOR_PAGE: 'New artwork for a page', PANEL_REPAIR: 'Repair a panel', PAGE_REWORK: 'Rework a page', ARTWORK_NORMALIZATION: 'Bring artwork to the page size',
  PAGE_REGION_PROPOSAL: 'Propose the panels and balloon areas of a page', PANEL_BORDER: 'Draw panel borders', COMPOSITION_PROPOSAL: 'Propose the composition of a book page', PAGE_ARTWORK_FROM_DIRECTION: 'Draw a new page from its direction', CREATIVE_IMAGE: 'Creative images (designs, styles, concept art)', STORY_HANDOFF_IMPORT: 'Import a story handoff'};
const STATE_WORDS = {WORKING: 'Draft', SELECTED: 'Approved', FINAL: 'Final', HUMAN_REVIEW_APPROVED: 'Approved', WITHDRAWN: 'Approval withdrawn', NO_DECISIONS: 'Not approved yet', FINAL_APPOINTED: 'Final', NO_FINAL: 'Not final', PAGE_NOT_READABLE: 'Cannot be read', DECISION_DATA_ERROR: 'Decision data cannot be read'};
const words = s => STATE_WORDS[s] || s;
const short = h => h ? h.slice(0, 12) + '…' : '—';
let current = null, editorUrl = null, looking = null, closed = false;

// ---- The workspace shell: destinations in the rail, where you are in the top bar ----
// Views without their own destination belong to one: the review views to Pages, the AI steps to the AI workspace, the backup to Settings.
const HOME = {review: 'pages', look: 'pages', connect: 'ai', layer1: 'ai', chats: 'ai', backup: 'settings'};
const PLACE = {overview: 'Overview', decisions: 'Inbox', story: 'Story', masters: 'Visuals', pages: 'Pages', production: 'Production', documents: 'Library', history: 'Archive', ai: 'AI workspace', orders: 'Work orders', lettering: 'Lettering', export: 'Export', reader: 'Reader', settings: 'Settings', start: 'Guide',
  review: 'Saved revision', look: 'Review', connect: 'Connect AI Assistant', layer1: 'Start Layer 1', chats: 'New AI chats', backup: 'Backup'};
const PARENT = {lettering: 'pages', export: 'pages', production: 'pages', orders: 'ai', review: 'pages', look: 'pages', connect: 'ai', layer1: 'ai', chats: 'ai', backup: 'settings'};
let viewNow = null, viewTyped = false;  // viewTyped: text or an edit that is not saved yet in the open view
const turns = {}, turn = v => (turns[v] = (turns[v] || 0) + 1);
function show(view, focus, leave) {
  if (viewTyped && view !== viewNow && !leave && viewNow) { const go = view, f = focus; notice('You have something here that is not saved yet. Save it first, or leave it.', 'warn', el('button', {onclick: ev => { ev.currentTarget.closest('.toast').remove(); viewTyped = false; viewDirty = false; show(go, f, true); }}, 'Leave without saving')); return; }
  for (const v of ['overview', 'start', 'pages', 'story', 'documents', 'masters', 'history', 'review', 'look', 'connect', 'layer1', 'chats', 'backup', 'reader', 'production', 'orders', 'decisions', 'ai', 'settings', 'lettering', 'export']) $('#view-' + v).hidden = v !== view;
  if (view !== viewNow) { viewDirty = false; viewTyped = false; const n = $('#changed-note'); if (n) n.remove(); }
  const dest = HOME[view] || view; viewNow = view;
  document.querySelectorAll('nav button').forEach(b => { const on = b.dataset.view === dest || b.dataset.view === view; b.classList.toggle('on', on); if (on) b.setAttribute('aria-current', 'page'); else b.removeAttribute('aria-current'); });
  const parent = PARENT[view];
  $('#crumbs').replaceChildren(...(parent ? [el('span', {}, PLACE[parent]), el('span', {'aria-hidden': 'true'}, '/')] : []), el('b', {}, PLACE[view] || view));
  document.title = `${PLACE[view] || view} · ${$('#project').textContent}`;
  if (focus) { $('#main').scrollTop = 0; $('#main').focus({preventScroll: true}); }
  if (view === 'overview') overview(); if (view === 'story') story(); if (view === 'documents') documentsView(); if (view === 'masters') masters(); if (view === 'history') historyView(); if (view === 'orders') orders(); if (view === 'production') production(); if (view === 'reader') reader(); if (view === 'decisions') inbox(); if (view === 'start') start(); if (view === 'lettering') lettering(); if (view === 'export') exportView(); if (view === 'ai') aiHub(); if (view !== 'look') looking = null;
}
document.querySelectorAll('nav button').forEach(b => b.onclick = () => show(b.dataset.view, true));
document.querySelectorAll('[data-goto]').forEach(b => b.onclick = () => show(b.dataset.goto, true));
// Alt + a number goes to a destination (shown in each button's tooltip), never while typing in a field.
// Earlier names stay in the tooltip, because guides and assistants still use them.
const FORMER = {decisions: 'Decisions', masters: 'Masters', documents: 'Documents', history: 'History', start: 'Start'};
document.querySelectorAll('nav button').forEach(b => { const t = b.querySelector('.label-t').textContent; b.title = t + (FORMER[b.dataset.view] ? ` (earlier: ${FORMER[b.dataset.view]})` : '') + (b.dataset.key ? ` · Alt+${b.dataset.key}` : ''); });
addEventListener('keydown', ev => { if (!ev.altKey || ev.ctrlKey || ev.metaKey || !/^Digit[0-9]$/.test(ev.code) || ev.target.isContentEditable || /^(INPUT|TEXTAREA|SELECT)$/.test(ev.target.tagName)) return; const b = document.querySelector(`nav button[data-key="${ev.code.slice(5)}"]`); if (b && !$('.rail').hidden) { ev.preventDefault(); show(b.dataset.view, true); } });
// ---- Theme: dark by default, light on request; the choice stays in this browser ----
function theme(t) {
  t = t === 'light' ? 'light' : 'dark'; document.documentElement.dataset.theme = t; try { localStorage.setItem('sandwich-theme', t); } catch (e) { /* the choice lasts for this tab only */ }
  $('#theme-toggle').setAttribute('aria-label', t === 'dark' ? 'Switch to the light theme' : 'Switch to the dark theme');
  document.querySelectorAll('[data-theme-set]').forEach(b => b.setAttribute('aria-pressed', b.dataset.themeSet === t ? 'true' : 'false'));
}
$('#theme-toggle').onclick = () => theme(document.documentElement.dataset.theme === 'light' ? 'dark' : 'light');
document.querySelectorAll('[data-theme-set]').forEach(b => b.onclick = () => theme(b.dataset.themeSet));
theme(document.documentElement.dataset.theme);
$('#connect-codex').onclick = () => connect();
$('#start-layer1').onclick = () => layer1();
$('#new-ai-chats').onclick = () => newChats();
$('#backup-comic').onclick = () => backupComic();
$('#other-comic').onclick = () => otherComic();
$('#close-studio').onclick = () => closeStudio();
$('#close-editor').onclick = async () => { await human('/human/close-lettering', {}); await project(); };
$('#restart-editor').onclick = () => openEditor($('#restart-editor').dataset.page, true);

// ---- Editor status: only what the Studio observes right now ----
const EDITOR_TEXT = {EDITOR_READY: 'Lettering editor open', EDITOR_STARTING: 'Lettering editor starting', EDITOR_STOPPED: 'Lettering editor closed', EDITOR_FAILED: 'The lettering editor stopped'};
let projectTail = '', titles = {};
function editorStatus(e) {
  const s = e.saved_revision, page = e.page || e.restart_page || (s && s.page);
  let t = (EDITOR_TEXT[e.state] || e.state) + (page ? ` · ${page}` : '');
  if (e.state === 'EDITOR_FAILED') t += '. Press “Restart editor”: your saved work is not affected.';
  $('#editor-status').textContent = t + projectTail; $('#editor-status').dataset.state = e.state; $('#editor-status').className = e.state === 'EDITOR_FAILED' ? 'bad' : ''; $('#editor-status').title = e.detail || '';
  const save = $('#save-status'); save.dataset.saved = s && s.available ? 'yes' : 'unknown';
  save.textContent = s && s.available ? `✓ Saved · revision ${s.draft_revision}` + (s.latest_preview_revision === s.draft_revision ? ' · preview up to date' : s.latest_preview_revision != null ? ` · latest preview is of revision ${s.latest_preview_revision}` : ' · no preview yet') : s && s.error ? 'The saved state of this page cannot be read right now' : '✓ Every edit is saved as you make it';
  save.className = s && s.error ? 'bad' : 'ok';
  editorUrl = e.url; $('#close-editor').hidden = !e.page; $('#editor-link-top').hidden = !e.url; if (e.url) $('#editor-link-top').href = e.url;
  $('#restart-editor').hidden = !e.restart_page || e.state !== 'EDITOR_FAILED'; $('#restart-editor').dataset.page = e.restart_page || '';
}
setInterval(async () => { if (closed) return; try { editorStatus(await get('/api/editor')); badge(await get('/api/decisions')); if (looking) await stillCurrent().catch(() => {}); } catch (e) { if (closed) return; $('#save-status').textContent = ''; $('#editor-status').className = 'bad'; $('#editor-status').dataset.state = 'STUDIO_NOT_ANSWERING'; $('#editor-status').textContent = 'Sandwich Studio is not responding. Everything you saved is safe on disk. Start it again (double-click Start-Sandwich-Studio.cmd), then reload this page.'; } }, 4000);

async function closeStudio() {
  try { await post('/human/close-studio', {}); closed = true; $('#editor-status').textContent = 'Closing… What is being saved is finished first. If a decision window is open, answer it.';
    for (;;) { try { const r = await fetch('/api/health', {cache: 'no-store'}); if (!r.ok) break; await new Promise(d => setTimeout(d, 400)); } catch (e) { break; } }
    document.querySelector('main').replaceChildren(el('section', {class: 'card', id: 'studio-closed', role: 'status'}, el('h2', {}, 'Sandwich Studio is closed'), el('p', {}, 'Your work is saved. You can close this tab. To continue later, double-click Start-Sandwich-Studio.cmd.'))); document.querySelector('header').hidden = true; $('.rail').hidden = true; $('.shell').classList.add('closed'); $('#waiting').hidden = true; }
  catch (e) { tell($('#editor-status'), e, 'Not closed: '); }
}

// ---- The artwork viewer: fit, zoom (wheel, buttons, keys), pan (drag, arrows), full screen, and two versions compared
// side by side or with a slider. It only shows pictures; it records nothing. ----
function viewer(sources, {id, label = 'the page', start = 0} = {}) {
  const S = sources.filter(s => s && s.src); let a = Math.min(start, S.length - 1), b = S.length > 1 ? (a === 0 ? 1 : 0) : -1, mode = 'single', zoom = 0, x = 0, y = 0;
  const root = el('div', {class: 'viewer', 'data-mode': 'single'}), pct = el('span', {class: 'vw-pct', 'aria-live': 'polite'}, 'Fit');
  const img = (k, extra = {}) => el('img', {class: 'vw-img', alt: `${label}: ${S[k].label}`, src: S[k].src, draggable: 'false', ...extra});
  const stage = el('div', {class: 'vw-stage', tabindex: '0', role: 'region', 'aria-roledescription': 'picture viewer', 'aria-label': `Picture of ${label}. Plus and minus zoom, 0 fits, 1 shows actual size, the arrow keys move it.`}), layer = el('div', {class: 'vw-layer'});
  const swipe = el('input', {type: 'range', min: 0, max: 100, value: 50, class: 'vw-swipe', 'aria-label': 'Where the two versions meet'});
  const pick = (k, onchange, name) => el('select', {'aria-label': name, onchange: ev => onchange(Number(ev.target.value))}, ...S.map((s, n) => el('option', {value: n, selected: n === k}, s.label)));
  let main = null, other = null;
  const natural = () => main && main.naturalWidth ? [main.naturalWidth, main.naturalHeight] : [1, 1];
  const fit = () => { const [w, h] = natural(), r = stage.getBoundingClientRect(); return Math.max(0.01, Math.min((r.width - 16) / w, (r.height - 16) / h) || 1); };
  const scale = () => zoom || fit();
  let shownPct = ''; const apply = () => { const r = stage.getBoundingClientRect(); if (!r.width || !r.height) return; const s = scale(), [w, h] = natural(); if (!zoom) { x = (r.width - w * s) / 2; y = (r.height - h * s) / 2; }
    layer.style.transform = `translate(${x}px, ${y}px) scale(${s})`; layer.style.width = w + 'px'; layer.style.height = h + 'px'; const t = zoom ? Math.round(s * 100) + '%' : 'Fit'; if (t !== shownPct) pct.textContent = shownPct = t;
    if (other) other.style.clipPath = mode === 'swipe' ? `inset(0 0 0 ${swipe.value}%)` : ''; };
  const zoomTo = (s, cx, cy) => { const old = scale(), r = stage.getBoundingClientRect(); cx = cx ?? r.width / 2; cy = cy ?? r.height / 2; s = Math.max(fit() * .25, Math.min(8, s)); x = cx - (cx - x) * s / old; y = cy - (cy - y) * s / old; zoom = s; apply(); };
  const build = () => { main = img(a, {onload: apply, ...(id ? {id} : {})}); other = mode === 'swipe' && b >= 0 ? img(b, {class: 'vw-img vw-over', onload: apply}) : null; layer.replaceChildren(main, other || ''); root.dataset.mode = mode;
    side.replaceChildren(...(mode === 'side' && b >= 0 ? [el('figure', {class: 'vw-side'}, el('figcaption', {}, S[b].label), el('img', {class: 'vw-img', alt: `${label}: ${S[b].label}`, src: S[b].src}))] : []));
    capA.textContent = S[a].label; capB.textContent = b >= 0 ? S[b].label : ''; swipeRow.hidden = mode !== 'swipe'; pickB.hidden = mode === 'single'; apply(); };
  const dl = el('a', {class: 'ghost-link vw-download', href: S[a] ? (S[a].full || S[a].src) : '#', download: S[a] ? (S[a].name || 'page.png') : null, title: 'Save this version at full quality (400 dpi), as it is', onclick: ev => { if (!S[a]) ev.preventDefault(); else { ev.currentTarget.href = S[a].full || S[a].src; ev.currentTarget.download = S[a].name || 'page.png'; } }}, 'Download');
  const capA = el('span', {class: 'vw-cap'}), capB = el('span', {class: 'vw-cap'}), side = el('div', {class: 'vw-sides'});
  const pickA = pick(a, k => { a = k; build(); }, 'Which version'), pickB = pick(b, k => { b = k; build(); }, 'Compared with');
  const modeSeg = el('div', {class: 'seg', role: 'group', 'aria-label': 'Compare'}, ...[['single', 'One'], ['side', 'Side by side'], ['swipe', 'Slider']].map(([m, t]) => el('button', {'aria-pressed': m === mode ? 'true' : 'false', disabled: m !== 'single' && S.length < 2 ? '' : null, onclick: ev => { mode = m; modeSeg.querySelectorAll('button').forEach(q => q.setAttribute('aria-pressed', q === ev.currentTarget ? 'true' : 'false')); build(); }}, t)));
  const swipeRow = el('div', {class: 'vw-swiperow', hidden: ''}, capA, swipe, capB); swipe.oninput = apply;
  stage.addEventListener('wheel', ev => { ev.preventDefault(); const r = stage.getBoundingClientRect(); zoomTo(scale() * (ev.deltaY < 0 ? 1.15 : 1 / 1.15), ev.clientX - r.left, ev.clientY - r.top); }, {passive: false});
  let drag = null;
  stage.addEventListener('pointerdown', ev => { if (ev.button !== 0) return; drag = {px: ev.clientX, py: ev.clientY, x, y, moved: false}; stage.setPointerCapture(ev.pointerId); stage.classList.add('grab'); });
  stage.addEventListener('pointermove', ev => { if (!drag) return; if (!drag.moved) { if (Math.abs(ev.clientX - drag.px) + Math.abs(ev.clientY - drag.py) < 3) return; drag.moved = true; if (!zoom) zoom = fit(); } x = drag.x + ev.clientX - drag.px; y = drag.y + ev.clientY - drag.py; apply(); });
  const end = () => { drag = null; stage.classList.remove('grab'); }; stage.addEventListener('pointerup', end); stage.addEventListener('pointercancel', end);
  stage.addEventListener('dblclick', ev => { const r = stage.getBoundingClientRect(); if (zoom) { zoom = 0; apply(); } else zoomTo(1, ev.clientX - r.left, ev.clientY - r.top); });
  stage.addEventListener('keydown', ev => { const k = ev.key; if (ev.altKey || ev.ctrlKey || ev.metaKey) return;
    if (k === '+' || k === '=') zoomTo(scale() * 1.25); else if (k === '-') zoomTo(scale() / 1.25); else if (k === '0') { zoom = 0; apply(); } else if (k === '1') zoomTo(1);
    else if (/^Arrow/.test(k)) { if (!zoom) zoom = fit(); x += k === 'ArrowLeft' ? 60 : k === 'ArrowRight' ? -60 : 0; y += k === 'ArrowUp' ? 60 : k === 'ArrowDown' ? -60 : 0; apply(); } else return; ev.preventDefault(); });
  new ResizeObserver(() => apply()).observe(stage);
  const full = el('button', {class: 'ghost', onclick: () => document.fullscreenElement ? document.exitFullscreen() : root.requestFullscreen().catch(() => notice('Full screen is not available in this browser window.'))}, 'Full screen');
  root.append(el('div', {class: 'vw-bar'}, S.length > 1 ? pickA : el('span', {class: 'muted small'}, S[a] ? S[a].label : ''), pickB, S.length > 1 ? modeSeg : '', el('span', {class: 'grow'}),
      el('button', {class: 'ghost icon', 'aria-label': 'Zoom out', onclick: () => zoomTo(scale() / 1.25)}, '−'), pct, el('button', {class: 'ghost icon', 'aria-label': 'Zoom in', onclick: () => zoomTo(scale() * 1.25)}, '+'),
      el('button', {class: 'ghost', onclick: () => { zoom = 0; apply(); }}, 'Fit'), el('button', {class: 'ghost', onclick: () => zoomTo(1)}, '100%'), full, el('a', {class: 'ghost-link', href: S[a] ? S[a].src : '#', target: '_blank', rel: 'noopener', onclick: ev => { if (S[a]) ev.currentTarget.href = S[a].src; else ev.preventDefault(); }}, 'Open the picture'), dl),
    swipeRow, el('div', {class: 'vw-body'}, stage, side));
  stage.append(layer); if (S.length) build(); else stage.append(el('p', {class: 'muted', style: 'padding:24px'}, 'There is no picture to show yet.'));
  return root;
}

// Every version of a page worth looking at, newest first: what it looks like now, what you approved, the artwork alone, earlier saved revisions.
function pageContext(pg) { const h = pg.lettering.head; return `Comic: ${$('#project').textContent}\nPage: ${pg.title} (${pg.id}${pg.order ? ', book page ' + pg.order : ''})${h ? ', draft revision ' + h.revision : ''}\nState: ${words((pg.approval || {}).status || 'WORKING')}`; }
function pageSources(pg) {
  const id = pg.id, head = pg.lettering.head, ok = pg.saved_revisions.filter(r => r.verified), out = [];
  const now = head && ok.filter(r => r.state_hash === head.hash && r.head_revision === head.revision).pop(), last = now || ok[ok.length - 1];
  const T = (pg.title || id).replace(/[^A-Za-z0-9 ._-]+/g, '').slice(0, 60);
  if (last) out.push({key: 'now', label: now ? `Now (revision ${head.revision})` : `Latest saved preview (revision ${last.head_revision})`, src: `/page/${id}/export/${last.state_hash}/REVIEW.png`, full: `/page/${id}/export/${last.state_hash}/COMPOSITE_400DPI.png`, name: `${T} revision ${last.head_revision}.png`, note: now ? '' : 'Newer edits are saved, but have no preview yet.'});
  const ap = pg.approval || {}, fin = pg.final || {};
  if (ap.version_id && ap.status === 'HUMAN_REVIEW_APPROVED') out.push({key: 'approved', label: `Approved (revision ${ap.approved_editor_revision})`, src: `/page/${id}/version/${ap.version_id}/REVIEW.png`, full: `/page/${id}/version/${ap.version_id}/COMPOSITE_400DPI.png`, name: `${T} approved.png`});
  if (fin.status === 'FINAL_APPOINTED' && fin.version_id && fin.version_id !== ap.version_id) out.push({key: 'final', label: 'Final', src: `/page/${id}/version/${fin.version_id}/REVIEW.png`, full: `/page/${id}/version/${fin.version_id}/COMPOSITE_400DPI.png`, name: `${T} final.png`});
  out.push({key: 'art', label: 'Artwork without lettering', src: '/asset?path=' + encodeURIComponent(pg.artwork.path), name: `${T} artwork.${pg.artwork.path.split('.').pop()}`});
  if (pg.artwork.replaced && pg.artwork.initial) out.push({key: 'art-0', label: 'Earlier artwork', src: '/asset?path=' + encodeURIComponent(pg.artwork.initial.path), name: `${T} earlier artwork.${pg.artwork.initial.path.split('.').pop()}`});
  for (const r of ok.slice().reverse()) if (!last || r.state_hash !== last.state_hash) out.push({key: 'rev-' + r.head_revision, label: `Saved revision ${r.head_revision}`, src: `/page/${id}/export/${r.state_hash}/REVIEW.png`, full: `/page/${id}/export/${r.state_hash}/COMPOSITE_400DPI.png`, name: `${T} revision ${r.head_revision}.png`});
  return out;
}

// ---- Pages: the strip of the book on the left, the page itself in the middle, what you can do with it on the right ----
let stripFilter = localStorage.getItem('sandwich-strip-filter') || 'all', stripSearch = '', thumbs = {};
const STRIP_FILTERS = [['all', 'All pages'], ['WORKING', 'Drafts'], ['SELECTED', 'Approved'], ['FINAL', 'Final'], ['attention', 'Needs attention']];
const STORY_FINE = ['CURRENT', 'NOT_FROM_STORY', 'PAGE_DIALOGUE_REVISED'];
const attention = pg => !!(pg.problem || !pg.artwork.current || (pg.story_source && !STORY_FINE.includes(pg.story_source.state)) || (pg.script && pg.script.state === 'SCRIPT_CHANGED') || (pg.decisions && pg.decisions.recovery_required));
async function project() {
  const p = await get('/api/project');
  $('#project').textContent = p.display_name; $('#project').title = `${p.project_id} · Sandwich Studio`; document.title = `${viewNow ? (PLACE[viewNow] || viewNow) + ' · ' : ''}${p.display_name}`;
  $('#project-mark').textContent = (p.display_name.match(/[\p{L}\p{N}]/gu) || ['S']).slice(0, 1).join('').toUpperCase();
  const rec = Object.fromEntries((p.recorded_pages || []).map(r => [r.lettering_page || r.id, r]));
  projectTail = !p.provider ? '' : ` · project records via ${p.provider.name} (${p.provider.decisions_writable ? 'writable' : 'read-only'})`;
  titles = Object.fromEntries(p.pages.map(x => [x.id, x.title])); editorStatus(p.editor);
  if (p.pages.length && !Object.keys(thumbs).length) { try { const r = await get('/api/reader'); for (const x of r.pages) if (x.image) thumbs[x.page] = x.image; } catch (e) { /* the strip shows names only */ } }
  lastProject = {p, rec}; drawStrip(lastProject); return p;
}
let lastProject = null, stripTimer = null;
function drawStrip({p, rec}) {  // what the Studio last sent, filtered here: searching asks the Studio nothing
  const q = stripSearch.trim().toLowerCase(), shown = p.pages.filter(pg => (stripFilter === 'all' || (stripFilter === 'attention' ? attention(pg) : pg.review_state === stripFilter)) && (!q || `${pg.order} ${pg.title} ${pg.id}`.toLowerCase().includes(q)));
  $('#page-list').replaceChildren(...(p.pages.length ? [] : [el('div', {class: 'empty-state small'}, el('p', {}, 'No pages yet.'), el('button', {class: 'primary', onclick: () => newPage()}, 'Make the first page'))]),
    ...(p.pages.length && !shown.length ? [el('p', {class: 'muted small'}, 'No page matches what you chose to show.')] : []),
    ...shown.map(pg => el('div', {class: 'card strip-page' + (pg.id === current ? ' sel' : ''), 'data-page': pg.id, role: 'button', tabindex: '0', 'aria-current': pg.id === current ? 'true' : null, onclick: () => page(pg.id), onkeydown: ev => { if (ev.key === 'Enter' || ev.key === ' ') { ev.preventDefault(); page(pg.id); } }},
    el('div', {class: 'strip-thumb'}, thumbs[pg.id] ? el('img', {src: thumbs[pg.id], alt: '', loading: 'lazy'}) : el('span', {}, pg.order)),
    el('div', {class: 'strip-text'}, stripPick ? el('label', {class: 'strip-pick small', onclick: ev => ev.stopPropagation(), onkeydown: ev => ev.stopPropagation()}, el('input', {type: 'checkbox', class: 'strip-pick-box', 'data-page': pg.id, checked: stripPick.has(pg.id) ? '' : null, 'aria-label': `Select ${pg.title}`, onchange: ev => { if (ev.target.checked) stripPick.add(pg.id); else stripPick.delete(pg.id); pickBar(); }}), ' Select') : '', el('h3', {}, `${pg.order}. ${pg.title}`),
    el('div', {}, el('span', {class: 'st ' + (STATE_CLASS[pg.review_state] || ''), 'data-state': pg.review_state}, words(pg.review_state)), pg.decisions && pg.decisions.newer_working_version ? el('span', {class: 'muted small'}, ' · newer draft waiting') : ''),
    rec[pg.id] ? el('div', {class: 'recorded-states small'}, 'Recorded: ', ...rec[pg.id].states.map(s => el('span', {class: 'state'}, s))) : '',
    pg.story_source && !STORY_FINE.includes(pg.story_source.state) ? el('div', {class: 'bad small', 'data-story-state': pg.story_source.state}, 'The story changed after this page was made') : '',
    pg.story_source && pg.story_source.state === 'PAGE_DIALOGUE_REVISED' ? el('div', {class: 'muted small', 'data-story-state': pg.story_source.state}, 'The dialogue of this page was revised and is no longer word for word the story') : '',
    pg.script_source && pg.script_source.not_in_script && pg.script_source.not_in_script.length ? el('div', {class: 'muted small', 'data-not-in-script': pg.script_source.not_in_script.length}, `${pg.script_source.not_in_script.length} line(s) on this page are not in the script ${pg.script_source.document}`) : '',
    pg.script && pg.script.state === 'SCRIPT_CHANGED' ? el('div', {class: 'bad small', 'data-script-state': pg.script.state}, `The appointed script no longer holds ${pg.script.entries_not_in_script.length} of this page's lines (${pg.script.document}). The lettering is not changed.`) : '',
    pg.problem ? el('div', {class: 'bad small', 'data-problem': pg.id}, 'This page could not be read. Your other pages are not affected. ' + pg.problem) : pg.artwork.current ? '' : el('div', {class: 'bad small'}, 'The artwork file has changed since it was added to this page'),
    pg.incomplete_previews ? el('div', {class: 'tag'}, 'An interrupted preview is kept but not used') : ''))));
}
// ---- Approve selected pages (issue #62): choose pages in the strip, see exactly which version of each, approve them with one window ----
let stripPick = null;
function pickBar() {
  const b = $('#strip-pickbar'); if (!b) return; b.hidden = !stripPick; if (!stripPick) { b.replaceChildren(); return; }
  const n = stripPick.size; b.replaceChildren(el('span', {class: 'muted small', role: 'status'}, n ? `${n} selected` : 'Tick the pages you want to approve or export'), el('button', {class: 'primary', id: 'strip-approve', disabled: n ? null : '', onclick: () => approveSelected([...stripPick])}, n ? `Look at ${n} and approve…` : 'Look and approve…'), el('button', {id: 'strip-export-picked', disabled: n ? null : '', onclick: () => exportView({pages: [...stripPick]})}, n ? `Export ${n}…` : 'Export…'));
}
async function approveSelected(ids) {
  show('pages', true); current = null; const box = $('#page-detail'), msg = el('div', {role: 'status'}), rows = el('div', {class: 'approve-list'}), go = el('button', {class: 'primary', id: 'pages-approve', disabled: ''}, 'Approve');
  box.replaceChildren(el('div', {class: 'page-head'}, el('div', {}, el('div', {class: 'ov-label'}, 'Pages'), el('h2', {}, 'Approve selected pages'), el('p', {class: 'muted'}, 'Each page is shown as the exact version that would be approved. Windows asks you once for all of them; each one is checked again and recorded on its own. Approving is not FINAL. The full before-and-after review stays one click away.'))), rows, el('div', {class: 'row'}, go, el('button', {class: 'ghost', onclick: () => { stripPick = null; pickBar(); if (lastProject) drawStrip(lastProject); page(ids[0]); }}, 'Cancel')), msg);
  const ok = []; let pending = 0;
  const sync = () => { const n = ok.filter(x => x.shown).length; go.disabled = !n || pending > 0; go.textContent = n ? `Approve ${n} page${n === 1 ? '' : 's'}` : 'Approve'; };
  for (const id of ids) {
    const row = el('div', {class: 'card approve-row', 'data-page': id}, el('b', {}, titles[id] || id), el('span', {class: 'muted small'}, ' Preparing…')); rows.append(row);
    let r; try { r = await human('/human/review', {page: id}); } catch (e) { row.replaceChildren(el('b', {}, titles[id] || id), el('p', {class: 'bad'}, 'Cannot be approved now: ' + e.message)); continue; }
    const no = !r.after ? (r.state === 'NO_DRAFT' ? 'This page has no lettering yet.' : 'The latest edits have no preview yet: save a preview in the lettering editor first.') : r.state === 'ALREADY_APPROVED' ? 'This exact version is already approved.' : r.blockers.length ? 'It has a technical problem that must be fixed first.' : r.warnings.length ? 'It has findings that you accept or not: review it on its own.' : !r.can_approve ? (why_not(r) || 'It cannot be approved here now.') : null;
    const item = {page: id, version_id: r.after && r.after.version_id, shown: false}; if (!no) { ok.push(item); pending++; }
    const img = r.after ? el('img', {class: 'art', alt: `${titles[id] || id}: the version to approve`, src: r.after.image, onload: ev => { if (!no && ev.target.naturalWidth > 1) { item.shown = true; pending--; sync(); } }, onerror: () => { if (!no) { pending--; msg.className = 'bad'; msg.textContent = 'A picture could not be shown; that page is left out.'; sync(); } }}) : el('div', {class: 'strip-thumb'}, el('span', {}, '—'));
    row.replaceChildren(el('div', {class: 'approve-art'}, img), el('div', {}, el('h3', {}, titles[id] || id), r.after ? el('p', {class: 'muted small'}, `Revision ${r.after.revision}${r.notes.length ? ` · ${r.notes.length} note(s), shown here, not accepted` : ''}`) : '',
      no ? el('p', {class: 'warn'}, 'Not included: ' + no) : el('p', {class: 'ok small'}, 'Included'), el('div', {class: 'row'}, el('button', {class: 'ghost', onclick: () => look(id)}, 'Full before-and-after review'))));
  }
  sync();
  go.onclick = async () => { msg.className = 'muted'; msg.textContent = '';
    try { const out = await task('pages-approve', 'Approving pages', () => human('/human/pages-approve', {items: ok.filter(x => x.shown)}), {button: go, stage: 'Waiting for your answer in the decision window'}); if (!out) return;
      thumbs = {}; stripPick = null; pickBar(); await project().catch(() => {});
      msg.className = 'card ok'; msg.replaceChildren(el('b', {}, `${out.results.filter(x => x.outcome === 'CONFIRMED').length} approved.`), el('ul', {}, ...out.results.map(x => el('li', {'data-outcome': x.outcome}, `${titles[x.page] || x.page} — ${OUTCOME_WORDS[x.outcome] || x.outcome}`, x.reason ? el('span', {class: 'muted'}, ' (' + why(x.reason) + ')') : ''))), el('p', {class: 'muted small'}, out.id ? `Recorded as ${out.id}. Each approval is also kept with its page.` : 'Nothing was recorded.'));
      notice(`${out.results.filter(x => x.outcome === 'CONFIRMED').length} page(s) approved. Not FINAL.`, 'ok'); go.disabled = true;
    } catch (e) { tell(msg, e, 'Nothing was approved: '); } };
}
const why_not = r => r.approval && r.approval.output_note ? why(r.approval.output_note) : null;
function pagesChrome() {  // the strip's own controls; drawn once
  if ($('#strip-tools')) return;
  const f = el('select', {id: 'strip-filter', 'aria-label': 'Show pages', onchange: ev => { stripFilter = ev.target.value; localStorage.setItem('sandwich-strip-filter', stripFilter); if (lastProject) drawStrip(lastProject); }}, ...STRIP_FILTERS.map(([k, t]) => el('option', {value: k, selected: k === stripFilter}, t)));
  const s = el('input', {type: 'search', id: 'strip-search', placeholder: 'Find a page', 'aria-label': 'Find a page', oninput: ev => { stripSearch = ev.target.value; clearTimeout(stripTimer); stripTimer = setTimeout(() => { if (lastProject) drawStrip(lastProject); }, 150); }});
  const sel = el('button', {class: 'ghost', id: 'strip-select', 'aria-pressed': 'false', onclick: () => { stripPick = stripPick ? null : new Set(); sel.setAttribute('aria-pressed', stripPick ? 'true' : 'false'); sel.textContent = stripPick ? 'Stop selecting' : 'Select pages'; pickBar(); if (lastProject) drawStrip(lastProject); }}, 'Select pages');
  $('#page-strip').prepend(el('div', {id: 'strip-tools', class: 'strip-tools'}, el('div', {class: 'row'}, el('button', {class: 'primary', id: 'page-new', onclick: () => newPage()}, 'New page'), el('button', {class: 'ghost', onclick: () => { show('production', true); setTimeout(() => { const b = $('#arrange-book'); if (b) b.scrollIntoView(); }, 600); }}, 'Arrange the book')), el('div', {class: 'row'}, sel, el('button', {class: 'ghost', id: 'strip-export', onclick: () => exportView()}, 'Export…')), el('div', {id: 'strip-pickbar', class: 'row', hidden: ''}), f, s));
  const t = el('button', {class: 'ghost icon', id: 'strip-toggle', 'aria-label': 'Hide the page strip', 'aria-expanded': 'true', onclick: () => { const w = $('#pages-ws'); w.classList.toggle('no-strip'); const off = w.classList.contains('no-strip'); t.setAttribute('aria-expanded', off ? 'false' : 'true'); t.setAttribute('aria-label', off ? 'Show the page strip' : 'Hide the page strip'); localStorage.setItem('sandwich-strip', off ? 'off' : 'on'); }}, '⟨');
  $('#pages-ws').prepend(t); if (localStorage.getItem('sandwich-strip') === 'off') t.click();
}

async function page(id) {
  pagesChrome(); current = id; thumbs = {}; const pg = await get('/api/page/' + id); await project();
  const rev = pg.lettering.revisions.slice().reverse(), head = pg.lettering.head, whole = pg.saved_revisions.filter(r => r.verified), src = pageSources(pg);
  const insp = localStorage.getItem('sandwich-inspector') !== 'off', fold = el('button', {class: 'ghost', id: 'inspector-toggle', 'aria-expanded': insp ? 'true' : 'false', 'aria-controls': 'page-inspector'}, insp ? 'Hide details panel' : 'Show details panel');
  $('#page-detail').replaceChildren(
    el('div', {class: 'page-head'}, el('div', {}, el('div', {class: 'ov-label'}, `Page ${pg.order || ''}`), el('h2', {}, pg.title)), el('span', {class: 'st ' + (STATE_CLASS[(pg.final || {}).status === 'FINAL_APPOINTED' ? 'FINAL' : (pg.approval || {}).status] || 'draft')}, (pg.final || {}).status === 'FINAL_APPOINTED' ? 'Final' : words((pg.approval || {}).status || 'WORKING')),
      el('div', {class: 'row', id: 'page-actions'},
        el('button', {id: 'look-at-page', class: 'primary', onclick: () => look(id)}, 'Review this page'),
        el('button', {id: 'open-editor', onclick: () => openEditor(id)}, 'Open in lettering editor'),
        el('button', {class: 'ghost', onclick: () => askCodex(pageContext(pg), 'this page')}, 'Ask AI Assistant…'), el('button', {class: 'ghost', onclick: () => page(id)}, 'Refresh'), fold)),
    el('p', {id: 'open-result', class: 'muted', role: 'status'}),
    el('div', {class: 'page-body' + (insp ? '' : ' no-inspector')},
      el('div', {class: 'page-canvas'}, viewer(src, {id: 'page-picture', label: pg.title}), src[0] && src[0].note ? el('p', {class: 'muted small'}, src[0].note) : '', pg.artwork.current ? '' : el('div', {class: 'bad'}, 'The artwork file has changed since it was added to this page.')),
      el('div', {class: 'inspector', id: 'page-inspector'},
        el('div', {id: 'page-decisions'}),
        el('section', {id: 'replace-art', class: 'card'}, el('h3', {}, 'Replace artwork, keep lettering'), el('button', {id: 'replace-art-open', onclick: () => replaceArt(id)}, 'Choose replacement artwork…')),
        more('History and checkpoints', el('div', {id: 'page-history'})),
    more('Details',
      el('div', {class: 'mono'}, `${pg.id} · ${pg.story_beat || ''} · masters: ${pg.masters.join(', ') || '—'}`),
      el('h3', {}, 'Artwork'), el('img', {class: 'art', alt: 'page artwork', loading: 'lazy', src: '/asset?path=' + encodeURIComponent(pg.artwork.path), style: 'max-height:420px'}),
      el('div', {class: 'mono'}, `artwork ${pg.artwork.path} · sha256 ${short(pg.artwork.sha256)} · ${pg.artwork.current ? 'matches binding' : 'STALE'}${pg.artwork.replaced ? ' · replaced in this draft (earlier artwork kept: ' + pg.artwork.initial.path + ')' : ''}`),
      el('h3', {}, 'Working draft'),
      el('div', {class: 'mono'}, head ? `revision ${head.revision} · state ${head.hash} · ${head.status}` : 'Not started (opening the editor creates revision 0)'),
      el('h3', {}, `Saved revisions (${whole.length})`),
      ...(pg.incomplete_previews || []).map(x => el('div', {class: 'tag', 'data-incomplete': x.state_hash}, `${short(x.state_hash)} · ${x.problem}`)),
      pg.saved_revisions.length ? el('table', {}, el('tr', {}, el('th', {}, 'Revision'), el('th', {}, 'State hash'), el('th', {}, 'Consistency'), el('th', {}, '')),
        ...pg.saved_revisions.slice().reverse().map(r => el('tr', {}, el('td', {}, r.head_revision), el('td', {class: 'mono'}, short(r.state_hash)),
          el('td', {class: r.verified ? 'ok' : 'bad'}, r.verified ? 'consistent' : 'NOT VALID: save this preview again'), el('td', {}, el('button', {'data-review': r.state_hash, onclick: () => review(id, r.state_hash)}, 'Review'))))) : el('p', {class: 'muted'}, 'None yet.'),
      el('h3', {}, `Revision history (${rev.length})`),
      el('table', {}, ...rev.slice(0, 30).map(r => el('tr', {}, el('td', {}, r.n), el('td', {}, r.operation), el('td', {}, r.actor || ''), el('td', {class: 'mono'}, short(r.new_hash))))),
      el('div', {id: 'decision-details'})))));
  fold.onclick = () => { const b = $('#page-detail .page-body'); b.classList.toggle('no-inspector'); const off = b.classList.contains('no-inspector'); fold.setAttribute('aria-expanded', off ? 'false' : 'true'); fold.textContent = off ? 'Show details panel' : 'Hide details panel'; localStorage.setItem('sandwich-inspector', off ? 'off' : 'on'); };
  if (pg.saved_revisions.some(r => !r.verified)) $('#page-decisions').append(el('div', {class: 'tag'}, 'A saved preview is not complete and is not used (see Details).'));
  if (pg.recorded) recorded(pg.recorded);
  pageHistory(id, $('#page-history'));
  await decisions(id, pg);
}

// ---- A new page from your own artwork and lines of the story; it is a draft, nothing is approved ----
async function newPage() {
  show('pages', true); pagesChrome(); current = null; const box = $('#page-detail'), msg = el('div', {role: 'status'}); let s, p;
  try { [s, p] = await Promise.all([get('/api/story'), get('/api/project')]); } catch (e) { tell(msg, e); box.replaceChildren(msg); return; }
  const cur = s.versioned && s.versioned.current;
  if (!cur) { box.replaceChildren(el('div', {class: 'page-head'}, el('h2', {}, 'New page')), el('div', {class: 'empty-state'}, el('h3', {}, 'A page takes its lines from the story'), el('p', {class: 'muted'}, 'Write or appoint the story first. Then come back here, choose your artwork and the lines that belong on the page.'), el('button', {class: 'primary', onclick: () => show('story', true)}, 'Go to the story'))); return; }
  const m = cur.manifest, taken = new Set(p.pages.map(x => x.id)); let n = p.pages.length + 1; while (taken.has(`PAGE_${String(n).padStart(3, '0')}`)) n++;
  const pid = el('input', {id: 'new-page-id', value: `PAGE_${String(n).padStart(3, '0')}`, size: 14, 'aria-label': 'Page id (letters, digits and _; it never changes)'}), title = el('input', {id: 'new-page-title', size: 40, maxlength: 120, placeholder: 'Title of the page', 'aria-label': 'Title of the page'});
  const pic = el('div', {class: 'new-page-art'}, el('p', {class: 'muted'}, 'No artwork chosen yet.')); let art = null;
  const file = el('input', {type: 'file', hidden: '', accept: 'image/png,image/jpeg', onchange: async () => { const f = file.files[0]; if (!f) return; msg.className = 'muted'; msg.textContent = 'Checking the image…';
    try { const r = await fetch('/human/art-candidate?name=' + encodeURIComponent(f.name), {method: 'POST', headers: {'Content-Type': 'application/octet-stream', 'X-Session': window.STUDIO_SESSION}, body: f}); const j = await r.json(); if (!r.ok) throw problem(j.error || r.status);
      art = j.path; pic.replaceChildren(el('img', {class: 'art', alt: 'the chosen artwork', src: '/art-candidate?path=' + encodeURIComponent(j.path), style: 'max-height:360px'}), el('p', {class: 'muted small'}, `${f.name} · ${j.dimensions.join(' × ')} px`)); msg.textContent = ''; sync(); } catch (e) { tell(msg, e, 'This image cannot be used: '); } }});
  const plan = (m.page_plan || []).find(x => x.page === pid.value), lines = [], boxes = [];
  for (const sc of m.scenes.slice().sort((a, b) => a.order - b.order)) for (const d of sc.dialogue || []) { const c = el('input', {type: 'checkbox', value: d.id, checked: plan && (plan.dialogue || []).includes(d.id) ? '' : null, onchange: () => sync()}); boxes.push(c); lines.push(el('label', {class: 'line-pick'}, c, el('span', {class: 'muted small'}, `${sc.title}: `), el('b', {}, (m.characters.find(x => x.id === d.speaker) || {}).name || d.speaker), ' ', d.text)); }
  const go = el('button', {class: 'primary', id: 'new-page-create', disabled: ''}, 'Make the page');
  const sync = () => { go.disabled = !(art && title.value.trim()); }; title.oninput = sync;
  go.onclick = async () => { msg.className = 'muted'; msg.textContent = '';
    try { const r = await task('page-new', 'Making the page', () => post('/human/page-new', {page: pid.value.trim(), title: title.value.trim(), art_asset: art, dialogue: boxes.filter(b => b.checked).map(b => b.value).join(',')}), {button: go, stage: 'Placing the lines and drawing the first preview'}); if (!r) return;
      thumbs = {}; const gap = (r.not_placed && r.not_placed.found) || []; const madeMsg = r.balloons === 0 ? `The page ${pid.value} is made (0 balloons). It is a draft: you can preview, review, or add dialogue later.` : `The page ${pid.value} is made. It is a draft: open it in the lettering editor to place the lines.`; notice(madeMsg + (gap.length ? ` Not placed: ${gap.length} line(s) in the ${[...new Set(gap.map(g => g.where))].join(' and ')} describe a caption or other text (${gap.slice(0, 2).map(g => '“' + g.line.slice(0, 60) + '”').join(', ')}${gap.length > 2 ? ', …' : ''}). Only spoken dialogue becomes balloons: add it yourself.` : ''), gap.length ? 'warn' : 'ok'); await project(); await page(pid.value.trim()); } catch (e) { tell(msg, e, 'The page was not made: '); } };
  box.replaceChildren(el('div', {class: 'page-head'}, el('h2', {}, 'New page'), el('p', {class: 'muted'}, 'From your own artwork and lines of the story. It is a draft; nothing is approved.')),
    el('div', {class: 'new-page'}, el('div', {class: 'card'}, el('h3', {}, '1. Artwork'), el('div', {class: 'row'}, el('button', {onclick: () => file.click()}, 'Choose a file…'), file), pic),
      el('div', {class: 'card'}, el('h3', {}, '2. Name'), el('div', {class: 'row'}, pid, title)),
      el('div', {class: 'card'}, el('h3', {}, '3. Lines on this page'), el('p', {class: 'muted small'}, plan ? 'The lines the story plans for this page are ticked. Change them as you like, or leave all unticked for a cover or dialogue-free page.' : 'Tick the lines that belong on this page, or leave all unticked for a cover or dialogue-free page. Ticked lines are placed in reading order; you move them in the lettering editor.'), el('div', {class: 'line-list'}, ...lines))),
    el('div', {class: 'row'}, go, el('button', {class: 'ghost', onclick: () => show('pages', true)}, 'Cancel')), msg);
}

function recorded(r) {
  const box = el('section', {id: 'recorded', class: 'card'}, el('h3', {}, 'Recorded project decisions (read-only, as the project recorded them)'),
    el('div', {}, 'States: ', ...r.states.map(s => el('span', {class: 'state'}, s, ' '))),
    ...(r.diagnostics || []).map(d => el('div', {class: 'bad'}, d)),
    ...r.recorded.filter(x => x.facts && x.facts.review_policy).map(x => el('div', {class: 'card', 'data-policy-note': x.facts.review_policy},
      el('b', {}, 'ORIGINAL RECORDED DECISION: '), `${x.status} under the project's own review policy ${x.facts.review_policy} (blockers ${x.facts.policy_blockers}, visual findings acknowledged ${x.facts.policy_visual_findings_acknowledged}).`,
      el('br'), el('b', {}, 'CURRENT GENERIC VALIDATION FINDINGS: '), 'shown by the Studio’s own checks (policy SCENE_FINDINGS/v1) in Review. ',
      el('span', {class: 'tag'}, 'Policy difference: the generic checks may list blocking findings that the recorded policy allowed. That does not change or invalidate the recorded decision.'))),
    el('table', {}, ...r.recorded.map(x => el('tr', {}, el('td', {}, x.kind), el('td', {}, x.status), el('td', {class: x.current ? 'ok' : 'muted'}, x.current ? 'current' : 'historical'),
      el('td', {}, x.detail), el('td', {}, x.image ? el('a', {href: '/provider-asset?key=' + encodeURIComponent(x.image), target: '_blank'}, 'image') : ''),
      el('td', {class: 'mono'}, Object.entries(x.facts || {}).map(([k, v]) => `${k}: ${v}`).join(' · '))))));
  $('#page-detail').append(box);
}

// ---- Page review & decisions (SELECTED via exact-version HUMAN page approval; FINAL as a separate decision) ----
const reviewAction = (body) => human('/human/page-review', body);
async function decisions(id, pg) {
  if (pg.decisions_writable === false) { $('#page-decisions').append(el('section', {id: 'decisions', class: 'card'}, el('h3', {}, 'Page review & decisions'),
    el('p', {class: 'muted'}, 'This project keeps its own record of SELECTED and FINAL decisions. The Studio shows them above as read-only and does not record decisions for this project.'))); $('#look-at-page').hidden = true; return; }
  const d = await get(`/api/page/${id}/approvals`); const st = d.status, fin = d.final, ph = d.phrases;
  const head = pg.lettering.head; const savedHead = head && pg.saved_revisions.some(r => r.state_hash === head.hash && r.head_revision === head.revision && r.verified);
  const msg = el('div', {id: 'decision-msg', class: 'muted', role: 'status'});
  const fail = e => tell(msg, e, e.decision === 'NOT_RECORDED' ? 'Not done: ' : '', e.decision === 'RECORDED' ? '' : e.decision === 'NOT_RECORDED' ? ' — no decision was recorded by this request.' : ' — It is not certain whether a decision was recorded. Press Refresh and look before you decide again.');
  const box = el('section', {id: 'decisions', class: 'card'});
  // status, in ordinary words
  const selText = st.status === 'HUMAN_REVIEW_APPROVED' ? `You approved revision ${st.approved_editor_revision} (SELECTED).`
    : st.status === 'WITHDRAWN' ? 'You withdrew the approval. The selected copy is kept and marked as work in progress.' : '';
  box.append(el('div', {id: 'selected-status', 'data-state': st.status}, el('span', {class: 'state'}, words(st.status)), ' ', st.status === 'NO_DECISIONS' ? '' : selText));
  if (st.newer_working_version) box.append(el('div', {class: 'tag', id: 'newer-draft'}, 'There is a newer draft. Your approval stays with the version you approved until you approve a new one.'));
  if (st.version_id && !st.source_still_current) box.append(el('div', {class: 'bad'}, 'The artwork has changed since this decision was recorded. The decision stays in the history but is no longer current.'));
  for (const [x, what] of [[st, 'SELECTED'], [fin, 'FINAL']]) if (x.output_state === 'RECOVERY_REQUIRED' || x.output_state === 'NOT_CHECKED') box.append(el('div', {class: 'bad', 'data-output-state': x.output_state}, (x.decision_state === 'RECORDED' ? `The ${what} decision shown here is recorded and stands. ` : `No ${what} decision is recorded. `) + (x.output_state === 'RECOVERY_REQUIRED' ? 'An interrupted step of its files is settled as soon as they are free. ' : 'Its copy is in use and cannot be checked now. ') + why(x.output_note) + ' Then press Refresh.', more('Technical details', el('div', {class: 'mono'}, x.output_note))));
  if (st.version_id && st.selected_copy_intact === false) box.append(el('div', {class: 'bad', id: 'selected-damaged'}, 'The selected copy or its record no longer matches the recorded decision (missing or altered file).'));
  box.append(el('div', {id: 'final-status', 'data-state': fin.status, hidden: fin.status === 'NO_FINAL' && st.status !== 'HUMAN_REVIEW_APPROVED' && fin.output_state !== 'RECOVERY_REQUIRED' ? '' : null}, el('span', {class: 'state'}, words(fin.status)), ' ', fin.status === 'FINAL_APPOINTED'
    ? (fin.final_copy_intact ? 'This page is FINAL. ' : fin.final_copy_intact === null ? 'This page is FINAL; its copy is in use and was not checked now. ' : 'This page is FINAL, but its FINAL COPY IS MISSING OR ALTERED. ')
      + (fin.matches_current_selected === null ? 'The selected copy is in use and was not compared now.' : fin.matches_current_selected ? '' : `The selection has changed since (now: ${words(fin.selected_status_now)}). This FINAL stays recorded until a new FINAL supersedes it.`)
    : 'FINAL is a separate decision. It never follows from an approval.'));
  // FINAL: separate, and only from the active SELECTED approval
  const finalPossible = st.status === 'HUMAN_REVIEW_APPROVED' && st.output_state === 'COMPLETE' && fin.output_state !== 'RECOVERY_REQUIRED' && st.source_still_current && !(fin.status === 'FINAL_APPOINTED' && fin.matches_current_selected);
  if (finalPossible) {
    const approver = el('input', {id: 'final-approver', 'aria-label': 'Approver name (optional)', placeholder: 'Approver name'}), layout = el('input', {id: 'final-layout', 'aria-label': 'Layout approval reference (optional)', placeholder: 'Layout approval reference'}), qa = el('input', {id: 'final-qa', 'aria-label': 'Final QA reference (optional)', placeholder: 'Final QA reference'});
    const btn = el('button', {id: 'appoint-final', onclick: async () => { btn.disabled = true; try { await reviewAction({operation: 'APPOINT_FINAL_PAGE', page: id, version_id: st.version_id, approval_event: st.hash, final_revision: fin.revision, final_base_hash: fin.hash, confirmation: ph.final, approver: approver.value, layout_reference: layout.value, final_qa_reference: qa.value}); await page(id); } catch (e) { fail(e); } finally { btn.disabled = false; } }}, 'Make the approved page FINAL');
    box.append(el('div', {class: 'row'}, btn, el('span', {class: 'muted'}, 'Copies the page you approved, unchanged. It does not say that the page is ready for print.')),
      more('Add references (optional)', el('p', {class: 'muted'}, 'They are recorded as you enter them; the product does not check them. What you leave empty is recorded as not given.'), el('div', {class: 'row'}, approver, layout, qa)));
  }
  if (st.status === 'HUMAN_REVIEW_APPROVED') box.append(more('Withdraw the approval', el('p', {class: 'muted'}, 'All work and history are kept. The selected copy is marked as work in progress.'), el('button', {id: 'withdraw-approval', onclick: async () => {
    try { await reviewAction({operation: 'WITHDRAW_PAGE_APPROVAL', page: id, version_id: st.version_id, approval_revision: st.revision, approval_base_hash: st.hash, confirmation: ph.withdraw}); await page(id); } catch (e) { fail(e); } }}, 'Withdraw active approval')));
  box.append(msg);
  const combWrap = el('div', {class: 'combined-review-box'});
  const loadCombined = async () => {
    combWrap.replaceChildren(el('p', {class: 'muted'}, 'Loading combined review…'));
    try {
      const cr = await get(`/api/page/${encodeURIComponent(id)}/combined-review`);
      const kids = [el('p', {class: 'muted small'}, cr.note)];
      const pics = [];
      if (cr.selected) pics.push(el('figure', {}, el('img', {class: 'art', alt: 'SELECTED', style: 'max-height:220px', src: cr.selected.image}), el('figcaption', {}, 'SELECTED')));
      if (cr.latest_preview) pics.push(el('figure', {}, el('img', {class: 'art', alt: 'Latest preview', style: 'max-height:220px', src: cr.latest_preview.image}), el('figcaption', {}, `Latest preview (rev ${cr.latest_preview.revision})`)));
      if (pics.length) kids.push(el('div', {class: 'row'}, ...pics));
      const scripts = (cr.source_documents || []).filter(doc => doc.type === 'SCENE_SCRIPT');
      if (scripts.length) {
        const scSel = el('select', {'aria-label': 'Scene script'}, ...scripts.map(sc => el('option', {value: sc.document}, `${sc.title} (${sc.document})`)));
        const propMsg = el('div', {role: 'status', class: 'small'});
        kids.push(el('div', {class: 'row'}, scSel, el('button', {class: 'ghost', onclick: async () => {
          propMsg.textContent = 'Creating candidate script version…';
          try {
            const res = await post('/human/propose-script-from-page', {page: id, document: scSel.value, source_version: cr.selected ? 'SELECTED' : 'CURRENT'});
            propMsg.className = 'ok small'; propMsg.textContent = `Candidate ${res.label} created (not appointed). Review it in Library or Inbox.`;
            loadCombined();
          } catch (e) { tell(propMsg, e, 'Could not propose script update: '); }
        }}, 'Propose script update from page wording')), propMsg);
      }
      if ((cr.source_documents || []).length) {
        kids.push(el('h4', {}, 'Source documents'), ...cr.source_documents.map(doc => el('div', {class: 'card small'},
          el('strong', {}, `${doc.title || doc.document} (${doc.type || ''})`),
          doc.has_unappointed_candidate ? el('span', {class: 'st draft'}, ' Unappointed candidate') : el('span', {class: 'muted'}, ' Current'),
          doc.diff && doc.diff.lines ? el('pre', {class: 'mono small'}, doc.diff.lines.slice(0, 40).join('\n')) : '')));
      }
      if ((cr.open_decisions || []).length) {
        kids.push(el('h4', {}, 'Open Inbox decisions & dependencies'), el('ul', {}, ...cr.open_decisions.map(od => el('li', {},
          el('b', {}, od.id), ` · ${od.kind}`,
          od.depends_on ? ` (depends on ${od.depends_on}: ${od.prerequisite_state}${od.blocked_by_prerequisite ? ' — BLOCKED until confirmed' : ''})` : ''))));
      }
      combWrap.replaceChildren(...kids);
    } catch (e) { tell(combWrap, e, 'Combined review unavailable: '); }
  };
  const strange = pg.script_source && pg.script_source.not_in_script;
  if (strange && strange.length) box.append(el('div', {class: 'card small', id: 'not-in-script'}, el('b', {}, `Not in the script ${pg.script_source.document} (${pg.script_source.label || pg.script_source.version_id})`), el('p', {class: 'muted small'}, 'The page was made from this script. These lines were written for the page or changed since; they do not come from the script.'),
    el('ul', {}, ...strange.map(x => el('li', {}, `Panel ${x.panel}, ${x.speaker || 'caption'}: “${x.text}”`)))));
  if (pg.script_source && pg.script_source.problem) box.append(el('p', {class: 'bad small'}, 'It cannot be checked now which lines are in the script: ' + pg.script_source.problem));
  box.append(more('Combined Revision & Source Review', el('button', {class: 'ghost', onclick: loadCombined}, 'Load combined page & source review'), combWrap));
  const altWrap = el('div', {class: 'alternates-box'});
  const loadAlts = async () => {
    altWrap.replaceChildren(el('p', {class: 'muted'}, 'Loading alternates…'));
    try {
      const al = await get(`/api/page/${encodeURIComponent(id)}/alternates`);
      if (!(al.alternates || []).length) { altWrap.replaceChildren(el('p', {class: 'muted'}, 'No alternate drafts for this page yet.')); return; }
      const cards = [
        el('figure', {}, el('img', {class: 'art', alt: al.current.page, style: 'max-height:220px', src: al.current.image}), el('figcaption', {}, `Current: ${al.current.page} (book page ${al.current.book_page ?? 'unnumbered'})`)),
        ...al.alternates.map(a => el('figure', {}, el('img', {class: 'art', alt: a.page, style: 'max-height:220px', src: a.image}), el('figcaption', {}, `${a.page} (${a.book_page ? 'book page ' + a.book_page : 'unnumbered alternate'})`),
          al.current.book_page && !a.book_page ? el('button', {class: 'primary', onclick: async () => {
            try {
              const p = await post('/human/numbering-proposal', {replace_page: al.current.page, alternate_page: a.page, reason: `Promote ${a.page} into book page ${al.current.book_page}`});
              await human('/human/decide', {kind: 'PAGE_NUMBERING', arguments: {proposal: p.proposal}});
              notice(`Promoted ${a.page} to book page ${al.current.book_page}. ${al.current.page} kept in unnumbered history.`, 'ok');
              await project();
            } catch (e) { fail(e); }
          }}, `Promote to book page ${al.current.book_page}`) : '')),
      ];
      altWrap.replaceChildren(el('p', {class: 'muted small'}, al.note), el('div', {class: 'row'}, ...cards));
    } catch (e) { tell(altWrap, e, 'Alternates unavailable: '); }
  };
  box.append(more('Compare alternate drafts', el('button', {class: 'ghost', onclick: loadAlts}, 'Compare alternates side-by-side'), altWrap));
  const dlgOps = el('textarea', {rows: 3, style: 'width:100%', placeholder: '[{"op":"replace","entry_id":"...","text":"..."}]', 'aria-label': 'Dialogue revision operations JSON'});
  const dlgMsg = el('div', {role: 'status', class: 'small'}), dlgSeen = el('div', {id: 'dialogue-preview'}), dlgPicks = {}; let dlgShown = null;
  const dlgApply = el('button', {class: 'primary', disabled: '', onclick: async () => { try { const r = await post('/human/dialogue-revision-apply', {page: id, ops: dlgShown.ops, tails: dlgShown.tails, change_sha256: dlgShown.r.change_sha256}); notice(`Applied: draft revision ${r.new_revision}. One Undo in the lettering editor takes it back.`, 'ok'); await page(id); } catch (e) { tell(dlgMsg, e, 'Not applied: '); } }}, 'Apply dialogue revision');
  const dlgForget = () => { dlgShown = null; dlgApply.disabled = true; dlgSeen.replaceChildren(); }; let dlgTurn = 0;
  const again = () => el('button', {class: 'ghost', onclick: () => { for (const k of Object.keys(dlgPicks)) delete dlgPicks[k]; dlgPreview(); }}, 'Choose the tails again');
  const dlgPreview = async () => {  // Apply is possible only for exactly what is shown here
    dlgForget(); const turn = ++dlgTurn; dlgMsg.className = 'muted small'; dlgMsg.textContent = 'Working out what changes…';
    try {
      const ops = JSON.parse(dlgOps.value), tails = {...dlgPicks}, r = await post('/human/dialogue-revision-preview', {page: id, ops, tails}); if (turn !== dlgTurn) return;
      dlgSeen.replaceChildren(...dialogueChanges(r), ...tailQuestions(r.choices, dlgPicks, dlgPreview), ...Object.keys(tails).length ? [again()] : []);
      dlgShown = {ops, tails, r}; dlgApply.disabled = !r.valid; dlgMsg.className = r.valid ? 'ok small' : 'bad small'; dlgMsg.textContent = r.valid ? 'This is exactly what Apply does. Nothing is changed yet.' : r.choices.length ? 'Choose where the tail points; then you can apply it.' : 'It cannot be applied like this: it brings a new technical error.';
    } catch (e) { if (turn === dlgTurn) { tell(dlgMsg, e, 'Preview failed: '); if (Object.keys(dlgPicks).length) dlgSeen.replaceChildren(again()); } } };
  dlgOps.oninput = () => { dlgTurn++; dlgForget(); for (const k of Object.keys(dlgPicks)) delete dlgPicks[k]; dlgMsg.textContent = ''; };
  box.append(more('Edit dialogue', el('p', {class: 'muted small'}, 'Preview or apply page-scoped dialogue revisions (add, replace, remove) as a new draft without rewriting the appointed script.'), dlgOps,
    el('div', {class: 'row'}, el('button', {class: 'ghost', onclick: dlgPreview}, 'Preview dialogue revision'), dlgApply), dlgMsg, dlgSeen));
  $('#page-decisions').append(box);
  // details: exact versions, identities and the decision history
  const cur = d.versions.filter(v => head && v.identity.state_hash === head.hash && v.editor_revision === head.revision).pop();
  const rows = [...d.history.map(e => ({kind: 'SELECTED', ...e})), ...d.final_history.map(e => ({kind: 'FINAL', ...e}))].sort((a, b) => b.time_utc - a.time_utc);
  $('#decision-details').append(el('h3', {}, 'Review version of the current draft'),
    el('div', {class: 'mono'}, head ? `current draft: revision ${head.revision} · ${short(head.hash)} · ${savedHead ? 'saved preview available' : 'no saved preview'}` : 'no draft yet'),
    el('button', {id: 'prepare-review', disabled: savedHead ? null : '', onclick: async () => { try { await reviewAction({operation: 'PREPARE_PAGE_REVIEW', page: id, expected_state_hash: head.hash, expected_revision: head.revision}); await page(id); } catch (e) { fail(e); } }}, 'Prepare review version'),
    cur ? el('div', {class: 'mono', id: 'version-id'}, `version ${cur.version_id} · state ${cur.identity.state_hash} · editor revision ${cur.editor_revision} · art ${short(cur.identity.art_sha256)} · composite ${short(cur.identity.composite_sha256)}`) : '',
    ...(cur ? [...cur.checks.blockers, ...cur.checks.warnings].map(f => el('div', {class: 'mono'}, `${f.level} ${f.code} ${(f.objects || []).join(', ')}`)) : []),
    el('div', {class: 'mono'}, `SELECTED ${st.status} · revision ${st.revision} · event ${short(st.hash)} · state ${short(st.approved_state_hash)}`), el('div', {class: 'mono'}, `FINAL ${fin.status} · revision ${fin.revision} · event ${short(fin.hash)}${fin.approver ? ' · approver ' + fin.approver : ''} · copy ${short(fin.selected_copy_sha256)}`),
    el('h3', {}, `Decision history (${rows.length})`), rows.length ? el('table', {id: 'decision-history'}, ...rows.map(e => el('tr', {},
    el('td', {}, e.kind), el('td', {}, e.revision), el('td', {}, e.status), el('td', {class: 'mono'}, short(e.version_id)), el('td', {class: 'mono'}, short(e.event_hash)),
    el('td', {}, new Date(e.time_utc * 1000).toISOString().replace('T', ' ').slice(0, 19)), el('td', {class: 'muted'}, e.actor)))) : el('p', {class: 'muted'}, 'No decisions recorded.'));
}

// ---- Review: before and after, one sentence, three choices. Looking records nothing. ---------------------------------------
const BEFORE_WORDS = {APPROVED: 'the version you approved', APPROVED_EARLIER: 'a version whose approval you withdrew', EARLIER_PREVIEW: 'an earlier saved preview', PREPARED_EARLIER: 'the version prepared for review earlier'};
async function look(id) {
  show('look'); const box = $('#view-look'), turn = looking = {page: id}; current = id; box.replaceChildren(el('p', {class: 'muted'}, 'Preparing the review…'));
  let r; try { r = await human('/human/review', {page: id}); } catch (e) { if (looking === turn) { const m = el('div'); tell(m, e); box.replaceChildren(el('button', {onclick: () => { show('pages'); page(id); }}, '← Back to the page'), m); } return; }
  if (looking !== turn) return;
  turn.draft = r.draft; turn.after = r.after; turn.approval = r.approval; const msg = el('div', {id: 'look-msg', role: 'status'});
  const back = () => { show('pages'); page(id); };
  box.replaceChildren(el('h2', {}, r.title), el('p', {id: 'look-changed', class: 'bad', role: 'alert', hidden: ''}, 'This page changed after this review was opened. ', el('button', {onclick: () => look(id)}, 'Show the latest version')));
  if (!r.after) { box.append(el('p', {id: 'look-none'}, r.state === 'NO_DRAFT' ? 'This page has no lettering yet.' : r.state === 'NOT_REVIEWABLE' ? 'This page cannot be reviewed now. ' + why(r.problem) : 'The latest edits have no preview yet, so there is nothing current to review. Nothing older is shown in its place.'), el('div', {class: 'row'}, el('button', {onclick: () => { show('pages'); openEditor(id); }}, 'Open in lettering editor'), el('button', {onclick: back}, 'Not now')), r.problem ? more('Details', el('div', {class: 'mono'}, r.problem)) : ''); return; }
  const seen = {before: !r.before, after: false}; let busy = false;
  const fig = (what, p, label) => { const img = el('img', {class: 'art', id: 'look-' + what, alt: label, src: p.image, onload: ev => { if (ev.target.naturalWidth > 1) { seen[what] = true; sync(); } }, onerror: () => { seen[what] = false; tell(msg, new Error('A picture could not be shown, so this version cannot be approved here.')); msg.append(' ', el('button', {onclick: () => look(id)}, 'Try again')); sync(); }}); return el('figure', {}, el('figcaption', {}, el('b', {}, what === 'before' ? 'BEFORE' : 'AFTER'), ` — ${label}`), img); };
  const ack = r.warnings.length && !r.blockers.length ? el('input', {type: 'checkbox', id: 'look-ack', onchange: () => sync()}) : null;
  const yes = el('button', {id: 'look-approve', class: 'primary', disabled: ''}, 'Approve this page'), change = el('button', {id: 'look-change'}, 'Change something'), later = el('button', {id: 'look-later', onclick: back}, 'Not now');
  const sync = () => { yes.disabled = !(r.can_approve && !busy && !yes.dataset.old && seen.before && seen.after && (!ack || ack.checked)); };
  const form = el('div', {id: 'look-change-form', hidden: ''}); change.onclick = () => { form.hidden = !form.hidden; if (!form.hidden) changeForm(form, id, r); };
  yes.onclick = async () => { busy = true; sync(); msg.className = 'muted'; msg.textContent = '';
    try {
      const q = r.request, done = q ? await human('/human/decision', {id: q.id, request_sha256: q.request_sha256, answer: 'CONFIRM', shown: true, ...(ack ? {acknowledge_findings: ack.checked} : {})})
        : await reviewAction({operation: 'APPROVE_PAGE_VERSION', page: id, version_id: r.after.version_id, approval_revision: r.approval.revision, approval_base_hash: r.approval.hash, confirmation: 'APPROVE_EXACT_PAGE_REVIEW_VERSION', acknowledge_visual_findings: !!(ack && ack.checked), shown: true});
      const out = done.outcome ? done.outcome.result : done.result || done; const text = `Approved: revision ${r.after.revision} of this page.` + (out && out.output_state && out.output_state !== 'COMPLETE' ? ' Its copy is not complete yet; see the page.' : '') + ' It is not FINAL.';
      r.can_approve = false; msg.className = 'ok'; msg.textContent = text;
      try { await page(id); show('pages'); $('#open-result').className = 'ok'; $('#open-result').textContent = text; } catch (e) { msg.append(' The page could not be shown again now. Reload.'); }
    } catch (e) { tell(msg, e, e.decision === 'NOT_RECORDED' ? 'Not approved: ' : '', e.decision === 'RECORDED' ? '' : e.decision === 'NOT_RECORDED' ? ' — no decision was recorded.' : ' — It is not certain whether a decision was recorded. Go back to the page and look before you decide again.'); } finally { busy = false; sync(); } };
  box.append(el('p', {id: 'look-summary', class: 'lead'}, r.summary), r.request && r.request.note ? el('p', {class: 'muted'}, 'Your assistant says: ' + r.request.note) : '',
    el('div', {class: 'pair'}, r.before ? fig('before', r.before, `${BEFORE_WORDS[r.before.what]} (revision ${r.before.revision})`) : r.state === 'ALREADY_APPROVED' ? '' : el('figure', {class: 'empty', id: 'look-no-before'}, el('figcaption', {}, el('b', {}, 'BEFORE'), r.earlier_unavailable ? ' — the picture of the earlier version is not available' : ' — there is no earlier, different version to compare with')), fig('after', r.after, `the page as it is now (revision ${r.after.revision})`)),
    el('div', {id: 'look-state'}, el('span', {class: 'state', 'data-state': r.approval.status}, words(r.approval.status)), r.approval.status === 'HUMAN_REVIEW_APPROVED' ? ` revision ${r.approved_revision}` : ''),
    ...r.blockers.map(f => el('div', {class: 'bad', 'data-blocker': f.code}, 'Must be fixed first: ' + f.text)), ...r.warnings.map(f => el('div', {class: 'warn', 'data-warning': f.code}, f.text)),
    ack ? el('label', {}, ack, ' I have checked these findings in the picture and accept the page anyway (they stay recorded as accepted, not as fixed)') : '',
    ...r.notes.map(f => el('div', {class: 'muted', 'data-note': f.code}, 'Note: ' + f.text)),
    r.state === 'ALREADY_APPROVED' ? el('p', {class: 'ok', id: 'look-already'}, 'You have already approved exactly this version.') : '',
    el('div', {class: 'row choices'}, ...(r.state === 'ALREADY_APPROVED' ? [] : [yes]), change, later), form, msg,
    r.state === 'ALREADY_APPROVED' ? '' : el('p', {class: 'muted'}, 'When you approve, Windows asks you once more. Approving is not FINAL and does not say that the page is ready for print.'),
    more('Details', el('div', {class: 'mono'}, `${r.page} · version ${r.after.version_id}`), el('div', {class: 'mono'}, `state ${r.draft.state_hash}`), r.request ? el('div', {class: 'mono'}, `${r.request.id} · asked by ${r.request.requested_by}`) : '', ...[...r.blockers, ...r.warnings, ...r.notes].map(f => el('div', {class: 'mono'}, `${f.level} ${f.code}`))));
  if (!r.can_approve && r.approval.output_note) tell(msg, problem(r.approval.output_note));
}
async function stillCurrent() {  // the page may have changed, or another decision may have been made, while the HUMAN looks
  const turn = looking; if (!turn || !turn.draft) return; const pg = await get('/api/page/' + turn.page); if (looking !== turn) return; const h = pg.lettering.head;
  if (!h || h.hash !== turn.draft.state_hash || h.revision !== turn.draft.revision || pg.approval.hash !== turn.approval.hash) { $('#look-changed').hidden = false; const b = $('#look-approve'); if (b) { b.disabled = true; b.dataset.old = 'yes'; } }
}
const clip = async (text, area, out, done) => { let ok = false; try { await navigator.clipboard.writeText(text); ok = true; } catch (e) { ok = false; } out.className = ok ? 'ok' : 'muted'; out.textContent = ok ? done : 'Your browser did not allow copying. Select the text and copy it.'; if (!ok) { area.focus(); area.select(); } };
function changeForm(form, id, r) {
  const area = el('textarea', {id: 'change-text', rows: 3, 'aria-label': 'What should be different?', placeholder: 'What should be different? For example: move the second balloon up, away from the face.'}), out = el('p', {role: 'status'});
  form.replaceChildren(area, el('div', {class: 'row'}, el('button', {id: 'change-copy', onclick: () => { const t = `On the page “${r.title}” (${id}, revision ${r.after.revision}): ${area.value.trim()}`; if (!area.value.trim()) { out.className = 'muted'; out.textContent = 'Write what should be different first.'; return; } const pre = form.querySelector('.copy-text') || el('textarea', {class: 'copy-text', readonly: '', rows: 3, 'aria-label': 'Text for AI assistant'}); pre.value = t; if (!pre.parentNode) form.append(pre); clip(t, pre, out, 'Copied. Paste it into your AI assistant conversation. Nothing has been decided.'); }}, 'Copy for AI Assistant'), el('button', {onclick: () => { show('pages'); openEditor(id); }}, 'Change it myself')), out); area.focus();
}

// ---- Connect Codex: this comic, this folder, this version ------------------------------------------------------------------
async function connect() {
  show('connect'); const box = $('#view-connect'); let c; const msg = el('div', {role: 'status', id: 'connect-msg'});
  try { c = await get('/api/connect'); } catch (e) { tell(msg, e); box.replaceChildren(msg); return; }
  const out = el('div', {id: 'connect-text'});
  const go = el('button', {id: 'connect-copy', class: 'primary', disabled: c.ready ? null : '', onclick: async () => { go.disabled = true; try { const r = await human('/human/connect', {}); const pre = el('textarea', {id: 'connect-message', readonly: '', rows: 14, 'aria-label': 'First message for AI assistant'}); pre.value = r.message; const note = el('p', {role: 'status'}); out.replaceChildren(note, pre); await clip(r.message, pre, note, 'Copied. Open a new AI assistant conversation in the folder of your comic, paste it and send it.'); } catch (e) { tell(msg, e, 'Not connected: '); } finally { go.disabled = false; } }}, 'Copy the first message for your AI assistant');
  const row = (a, b) => el('tr', {}, el('th', {scope: 'row'}, a), el('td', {}, b));
  box.replaceChildren(el('h2', {}, 'Connect AI Assistant'), el('p', {class: 'lead', id: 'connect-project'}, 'This connects your AI assistant (Google Antigravity, OpenAI Codex, or compatible) to ', el('b', {}, c.name), ` with Sandwich Studio ${c.studio_version}.`),
    (() => {
      const cb = el('input', {type: 'checkbox', id: 'decision-wake-toggle', checked: c.decision_wake ? '' : null});
      const st = el('span', {class: 'muted small', id: 'decision-wake-status'}, c.decision_wake ? 'ON — waiting assistant wakes after you confirm in Inbox (grants no permission).' : 'OFF — assistant checks decision.news when you return.');
      cb.onchange = async () => { try { const r = await post('/human/decision-wake', {enabled: cb.checked}); st.textContent = r.enabled ? 'ON — waiting assistant wakes after you confirm in Inbox (grants no permission).' : 'OFF — assistant checks decision.news when you return.'; } catch (e) { cb.checked = !cb.checked; notice(e.message, 'bad'); } };
      return el('div', {class: 'card'}, el('label', {class: 'check'}, cb, ' ', el('strong', {}, 'Wake connected assistant after decisions (opt-in)')), ' ', st);
    })(),
    el('p', {id: 'connect-ready', class: c.ready ? 'ok' : 'bad'}, c.ready ? (c.last_used_utc && c.connections ? `✓ AI assistant is connected. Last used ${new Date(c.last_used_utc * 1000).toTimeString().slice(0, 5)}.` : '✓ Ready to connect.') : 'AI assistant cannot be connected now. ' + c.problems.map(why).join(' ')),
    el('ol', {}, el('li', {}, go), el('li', {}, 'In your AI assistant (Google Antigravity, OpenAI Codex, or compatible), start a new conversation in the folder of your comic, with its normal permissions (not full access): ', el('span', {class: 'mono', id: 'connect-folder'}, c.project_folder), ' ', el('button', {id: 'connect-copy-folder', onclick: ev => { const n = el('span', {role: 'status'}); ev.target.after(n); clip(c.project_folder, {focus() {}, select() {}}, n, ' Copied.'); }}, 'Copy folder')), el('li', {}, 'Paste the message and send it. The assistant answers with the name of this comic. Then ask in your own words.')), out, msg,
    el('p', {class: 'muted'}, 'The assistant can then work on this comic only: in any other comic it is refused before anything is changed. It can never approve anything; only you can.'),
    more('Details', el('table', {id: 'connect-details'}, row('Project id', c.project_id), row('Project folder', c.project_folder), row('Studio program folder', c.program_folder), row('Program', c.program_verified ? `matches its release (${c.program_identity})` : 'development copy, not a verified release'), row('Instructions for AI assistant', c.agents_md === 'present' ? 'AGENTS.md in the project (never changed by connecting)' : 'the project has no AGENTS.md; the message names the guides'), row('Operations the assistant can use', c.operations), row('Connections now', c.connections)),
      el('button', {id: 'connect-end', onclick: async () => { try { await human('/human/disconnect', {}); await connect(); $('#connect-msg').textContent = 'All connections to this comic have ended.'; } catch (e) { tell(msg, e); } }}, 'End all connections')));
}

// ---- Start Layer 1, Continue with new AI chats, Back up, Other comic ----------------------------------------------------------
function promptBox(text, id, label, done) {
  const area = el('textarea', {id, readonly: '', rows: 16, 'aria-label': label}); area.value = text; const note = el('p', {role: 'status'});
  return el('div', {}, el('div', {class: 'row'}, el('button', {class: 'primary', onclick: () => clip(text, area, note, done)}, 'Copy')), note, area);
}
async function layer1(handoff) {
  show('layer1'); const box = $('#view-layer1'); const msg = el('div', {role: 'status'});
  let r; try { r = await get('/api/layer1' + (handoff ? '?handoff=' + encodeURIComponent(handoff) : '')); } catch (e) { tell(msg, e); box.replaceChildren(msg); return; }
  const intro = el('p', {class: 'lead'}, 'Layer 1 is a normal AI chat that helps you think, plan and review. It cannot change anything on this computer. You decide; Codex does the local work.');
  if (r.needs_handoff) {
    box.replaceChildren(el('h2', {}, 'Start Layer 1'), intro, el('p', {}, 'This comic already has work in it. So that the new chat continues it instead of starting over, first make a handoff package for it.'), msg);
    await handoffStep(box, false); return;
  }
  box.replaceChildren(el('h2', {}, 'Start Layer 1'), intro,
    el('ol', {}, el('li', {}, 'Copy the text below.'), el('li', {}, 'Open a new conversation in your chat AI.'), r.variant === 'existing' ? el('li', {}, 'Attach the handoff package (', el('b', {}, r.handoff), ').') : '', el('li', {}, 'Paste the text and send it.')),
    promptBox(r.prompt, 'layer1-prompt', 'Prompt for Layer 1', 'Copied. Paste it into a new conversation in your chat AI.'), msg);
}
async function handoffStep(box, chats) {
  const msg = el('div', {role: 'status'}), story = el('input', {type: 'checkbox', id: 'handoff-story'}), docs = el('input', {type: 'checkbox', id: 'handoff-documents'}), pics = el('input', {type: 'checkbox', id: 'handoff-previews'}), list = el('div', {id: 'handoff-preview'});
  const coll = el('input', {id: 'handoff-archive', size: 16, placeholder: 'MAKING_OF', title: 'A collection of the Creative Archive (History). Empty: none.'});
  const opts = () => ({story_text: story.checked, documents: docs.checked, previews: pics.checked, ...(coll.value.trim() ? {archive: coll.value.trim()} : {})});
  const look = async () => { try { const p = await post('/human/handoff-preview', opts()); list.replaceChildren(el('p', {}, 'The package will hold these files. Open one to read exactly what is shared:'), ...Object.entries(p.files).map(([n, v]) => more(n, el('pre', {class: 'mono'}, String(v))))); } catch (e) { tell(msg, e); } };
  const make = el('button', {class: 'primary', id: 'handoff-create', onclick: async () => {
    make.disabled = true;
    try {
      const r = await task('handoff', 'Making the handoff package', () => post('/human/handoff-create', opts()), {stage: 'Reading the comic and writing the package'}); if (!r) return; msg.className = 'ok'; notice('The handoff package is made: ' + r.name, 'ok');
      msg.replaceChildren('Made: ' + r.name + ' (in the folder "' + r.folder + '" next to your comic). ', el('a', {href: r.download, download: r.name}, 'Download it'), '. Nothing was sent anywhere.');
      if (!chats) await layer1(r.name); else $('#chats-layer1').replaceChildren(el('button', {class: 'primary', id: 'chats-prompt', onclick: () => layer1(r.name)}, 'Show the prompt for the new Layer 1 chat'));
    } catch (e) { tell(msg, e); } finally { make.disabled = false; }
  }}, 'Create the package');
  story.onchange = look; docs.onchange = look; pics.onchange = look; coll.onchange = look;
  box.append(el('h3', {}, 'Handoff package for a new Layer 1 chat'), el('p', {class: 'muted'}, 'A small ZIP with the state of this comic, read from its own records. It is not a backup. It holds no connection codes, logs or folder paths, and it is never uploaded: you decide where it goes.'),
    el('p', {}, el('label', {}, story, ' Also include the story text')), el('p', {}, el('label', {}, docs, ' Also include the creative documents (scripts, canon, page maps, page directions: their current versions)')), el('p', {}, el('label', {}, pics, ' Also include small page previews')), el('p', {}, el('label', {}, 'Also include a collection of the Creative Archive, for bonus material: ', coll), el('span', {class: 'muted'}, ' Nothing in it is cleared for publication; you decide what becomes public.')), list, el('div', {class: 'row'}, make), msg);
  await look();
}
async function newChats() {
  show('chats'); const box = $('#view-chats'); const msg = el('div', {role: 'status'}), out = el('div', {id: 'chats-codex'});
  const go = el('button', {class: 'primary', id: 'chats-connect', onclick: async () => {
    go.disabled = true;
    try {
      const r = await human('/human/new-ai-chats', {});
      out.replaceChildren(promptBox(r.message, 'chats-message', 'First message for a new Codex conversation', 'Copied. Open a new Codex conversation in the folder of your comic, paste it and send it.'));
    } catch (e) { tell(msg, e); } finally { go.disabled = false; }
  }}, 'Show the message for a new Codex chat');
  box.replaceChildren(el('h2', {}, 'Continue with new AI chats'), el('p', {class: 'lead'}, 'When your AI chats have become long, continue with new ones. Your comic, its history and your decisions stay as they are.'),
    el('h3', {}, '1. A new Codex chat'), el('p', {}, 'Copy this message into a new Codex conversation. You decide which chats you use; an older chat keeps working too.'), go, out,
    el('h3', {}, '2. A new Layer 1 chat'), el('div', {id: 'chats-handoff'}), el('div', {id: 'chats-layer1'}), msg);
  await handoffStep($('#chats-handoff'), true);
}
async function backupComic() {
  show('backup'); const box = $('#view-backup'); const msg = el('div', {role: 'status'});
  const go = el('button', {class: 'primary', id: 'backup-make', onclick: async () => {
    msg.className = 'muted'; msg.textContent = 'Making the backup and checking it. This can take a while for a large comic; you can keep working elsewhere in the Studio.';
    try { const r = await task('backup', 'Backup', () => post('/human/backup', {}), {button: go, stage: 'Copying and checking every file'}); if (!r) return; msg.className = 'ok'; msg.textContent = 'Backup made and checked: ' + r.file + ' in the folder "' + r.folder + '" next to your comic. Keep a copy somewhere else too, for example on a USB stick.'; notice('Backup made and checked: ' + r.file, 'ok'); }
    catch (e) { tell(msg, e, 'No backup was made: '); notice('No backup was made. ' + e.message, 'bad'); }
  }}, 'Make a backup now');
  box.replaceChildren(el('h2', {}, 'Back up this comic'), el('p', {class: 'lead'}, 'A backup is one file with everything your comic needs: story, characters, pages, artwork, lettering, revisions, work orders and your decisions. You can bring it back on this or another computer with "Continue an existing comic".'), go, msg,
    more('Details', el('p', {}, 'Left out, because the Studio makes them again: the cache folder (locks, connections, temporary files) and a few derived files. The comic is only read. Before it says "Backup made", the new file is checked exactly as bringing it back would check it; if something in the comic needs attention first, you get no backup and a message that says what to settle.')));
}
async function otherComic() {
  try { await post('/human/other-comic', {}); $('#save-status').textContent = 'A new window opens with: create a new comic, or continue an existing one.'; } catch (e) { $('#save-status').textContent = e.message; }
}

// ---- Replace artwork, keep lettering (one HUMAN decision on the working draft; never an approval) ----
async function replaceArt(id) {
  const box = $('#replace-art'); const d = await get(`/api/page/${id}/artwork`); const msg = el('p', {id: 'replace-msg', class: 'muted'}); const out = el('div', {id: 'replace-preview'});
  const fail = e => { msg.className = 'bad'; msg.textContent = 'Refused: ' + e.message + ' — the page was not changed.'; };
  const unsure = e => { msg.className = 'bad'; msg.textContent = 'Not confirmed: ' + e.message + ' — press Refresh to see whether the page has a new revision.'; };
  const choose = async path => { out.replaceChildren(); msg.className = 'muted'; msg.textContent = 'Checking…'; try { showPreview(await human('/human/artwork-preview', {page: id, candidate: path})); msg.textContent = ''; } catch (e) { fail(e); } };
  const layer = (src, p, label) => { const [x, y, w, h] = p.art_rect_bleed_pt; return el('figure', {}, el('div', {class: 'overlay', style: 'position:relative;width:400px;aspect-ratio:495/756;background:#fff'},
    el('img', {alt: label, src, style: `max-height:none;max-width:none;position:absolute;left:${x / 4.95}%;top:${y / 7.56}%;width:${w / 4.95}%;height:${h / 7.56}%`}),
    el('img', {alt: 'existing lettering', class: 'lettering', src: 'data:image/svg+xml;charset=utf-8,' + encodeURIComponent(p.svg), style: 'max-height:none;max-width:none;position:absolute;left:0;top:0;width:100%;height:100%'})), el('figcaption', {}, label)); };
  const showPreview = p => { const ok = el('button', {id: 'replace-apply', class: 'primary'}, 'Use this artwork in a new draft revision');
    ok.onclick = async () => { ok.disabled = true; try { const r = await human('/human/replace-artwork', {page: id, candidate: p.candidate, expected_state_hash: p.head, expected_revision: p.revision, preview_digest: p.preview_digest}); if (r.editor_restarted && r.editor && r.editor.url) { editorUrl = r.editor.url; const fr = $('#lettering-frame'); if (fr) fr.src = r.editor.url + '?reloaded=' + Date.now(); } await page(id).catch(unsure); $('#open-result').textContent = 'Created a new draft revision with the replacement artwork. It is not approved. Use Undo in the lettering editor to go back to the earlier artwork.' + (r.editor_restarted ? ' The open lettering editor was refreshed.' : ''); } catch (e) { unsure(e); ok.disabled = false; } };
    out.replaceChildren(el('div', {class: 'thumbs'}, layer('/asset?path=' + encodeURIComponent(p.current.path), p, 'Now'), layer('/art-candidate?path=' + encodeURIComponent(p.candidate), p, 'With the replacement')),
      el('p', {}, `Same size (${p.dimensions.join(' × ')} px). ${p.balloons} balloon(s) stay exactly as they are. ${p.hard_findings} hard finding(s), ${p.warnings} warning(s), ${p.new_findings.length} new.`),
      ...p.new_findings.map(f => el('div', {class: 'bad'}, `${f.level} ${f.code}`)),
      el('p', {class: 'muted'}, 'The check compares size, files and lettering. It cannot judge whether the balloons still fit the new drawing: compare the two images. This only creates a working draft; SELECTED and FINAL do not change. Studio will ask you to confirm in a window on your desktop.'), el('div', {class: 'row'}, ok)); };
  const name = el('span', {class: 'muted'}, 'No file chosen');
  const file = el('input', {type: 'file', id: 'replace-file', hidden: '', accept: 'image/png,image/jpeg', onchange: async () => { const f = file.files[0]; if (!f) return; name.textContent = f.name; try {
    const r = await fetch('/human/art-candidate?name=' + encodeURIComponent(f.name), {method: 'POST', headers: {'Content-Type': 'application/octet-stream', 'X-Session': window.STUDIO_SESSION}, body: f}); const j = await r.json(); if (!r.ok) throw problem(j.error || r.status); await choose(j.path); } catch (e) { fail(e); } }});
  box.replaceChildren(el('h3', {}, 'Replace artwork, keep lettering'), el('p', {class: 'muted'}, 'Choose a PNG or JPEG with exactly the same pixel dimensions as the current artwork. The lettering editor can stay open; Studio refreshes it automatically after you confirm.'), el('div', {class: 'row'}, el('button', {id: 'replace-choose', onclick: () => file.click()}, 'Choose a file…'), name, file), msg,
    d.candidates.length ? el('div', {class: 'thumbs'}, 'Already in this project: ', ...d.candidates.map(c => el('figure', {}, el('img', {class: 'art', loading: 'lazy', alt: 'candidate', style: 'max-height:140px', src: '/art-candidate?path=' + encodeURIComponent(c.path)}), el('button', {'data-candidate': c.path, onclick: () => choose(c.path)}, 'Preview ' + short(c.sha256))))) : '', out);
}

async function openEditor(id, restart) {
  if (!$('#open-result')) await page(id);
  $('#open-result').textContent = 'Starting the lettering editor…'; if ($('#open-editor')) $('#open-editor').disabled = true;
  try { const r = await task('editor', 'Starting the lettering editor', () => human(restart ? '/human/restart-lettering' : '/human/open-lettering', {page: id}), {stage: 'Opening the page'}); if (!r) return; editorUrl = r.url; $('#open-result').replaceChildren('Editor ready for ', id, '. ', el('a', {href: r.url, target: 'sandwich-lettering', id: 'editor-link'}, 'Open it in its own tab'), '. Every edit is saved as you make it.'); await project().catch(() => {}); lettering(id); }
  catch (e) { tell($('#open-result'), e, 'Could not start the editor: '); }
  finally { if ($('#open-editor')) $('#open-editor').disabled = false; project(); }
}

async function review(pageId, hash) {
  const r = await get(`/api/page/${pageId}/revision/${hash}`); const pg = await get('/api/page/' + pageId); show('review');
  $('#view-review').replaceChildren(
    el('div', {class: 'row'}, el('button', {onclick: () => { show('pages'); page(pageId); }}, '← Back to page'), el('h2', {}, `Review · ${pg.title} · saved revision ${r.head_revision}`)),
    el('div', {class: 'card'}, el('b', {}, 'This view records nothing. '), 'Page approval (SELECTED) and FINAL are separate explicit decisions in the page’s “Page review & decisions” section.'),
    el('div', {class: 'card mono'}, `revision state hash ${r.state_hash}`, el('br'), `receipt status ${r.receipt.status} · head revision ${r.receipt.head_revision}`, el('br'),
      `source ${r.source && r.source.path} · sha256 ${r.source && r.source.sha256}`),
    el('h3', {}, 'Consistency checks (preview against saved revision; they detect damaged or mismatched files, but not files and a receipt that were forged together)'),
    el('table', {}, ...r.checks.map(c => el('tr', {}, el('td', {class: c.ok ? 'ok' : 'bad'}, c.ok ? 'OK' : 'FAIL'), el('td', {}, c.check)))),
    el('h3', {}, 'Source artwork · preview of this revision'),
    el('div', {class: 'thumbs'}, el('img', {class: 'art', alt: 'source artwork', src: '/asset?path=' + encodeURIComponent(r.source.path)}), r.files['REVIEW.png'] ? el('img', {class: 'art', id: 'review-preview', alt: 'revision preview', src: r.files['REVIEW.png']}) : el('span', {class: 'bad'}, 'No preview file')),
    el('p', {}, r.files['lettering.svg'] ? el('a', {href: r.files['lettering.svg'], target: '_blank'}, 'Open the lettering SVG of this revision') : ''),
    el('h3', {}, `Validation findings (${r.findings.length}; hard: ${Array.isArray(r.hard_findings) ? r.hard_findings.length : r.hard_findings ?? 0}; scene status ${r.scene_status})`),
    r.findings.length ? el('table', {}, ...r.findings.map(f => el('tr', {}, el('td', {}, f.level), el('td', {class: 'mono'}, f.code), el('td', {}, (f.objects || []).join(', '))))) : el('p', {class: 'muted'}, 'No findings.'),
    el('h3', {}, 'Lettering in this revision'),
    el('table', {}, ...(r.balloons || []).map(b => el('tr', {}, el('td', {class: 'mono'}, b.id), el('td', {}, b.speaker || ''), el('td', {}, b.text)))),
    el('details', {}, el('summary', {}, 'Codex handoff draft (inert, not sent)'), el('pre', {}, JSON.stringify(r.codex_handoff_draft, null, 1))));
}

async function story() {
  const t = turn('story'), s = await get('/api/story'), box = $('#view-story'), v = s.versioned, cur = v && v.current;
  const glance = await storyGlance(); if (t !== turns.story) return; viewDirty = false; viewTyped = false;
  const head = el('div', {class: 'view-head'}, el('div', {}, el('div', {class: 'ov-label'}, 'Story'), el('h2', {}, cur ? cur.manifest.project_title : s.title || 'Your story'),
      cur && cur.manifest.premise ? el('p', {class: 'lead'}, cur.manifest.premise) : el('p', {class: 'lead'}, cur ? '' : 'Write the story yourself here, or import one your planning chat made. Either way you appoint it.')),
    el('div', {class: 'actions'}, el('button', {class: 'primary', id: 'story-write', onclick: () => storyEditor(cur).catch(e => notice('The story cannot be opened for editing now. ' + e.message, 'bad'))}, cur ? 'Edit the story' : 'Write the story')));
  if (v) { await storyVersions(s); box.prepend(head, glance); return; }
  if (s.sections) { box.replaceChildren(head, el('div', {class: 'card'}, el('span', {class: 'state'}, s.state), ' ', s.note || ''),
    el('h3', {}, 'Sources'), el('table', {id: 'story-sources'}, ...s.sources.map(x => el('tr', {}, el('td', {}, x.role), el('td', {class: 'mono'}, x.path), el('td', {class: 'mono'}, short(x.sha256)), el('td', {class: x.current ? 'ok' : 'bad'}, x.current ? 'current' : 'STALE')))),
    ...s.sections.map(sec => el('details', {class: 'card'}, el('summary', {}, sec.title), el('table', {}, ...sec.items.map(it => el('tr', {}, el('td', {}, it.label), el('td', {}, it.detail), el('td', {class: 'mono'}, (it.pages || []).join(', ')))))))); box.append(glance); return; }
  box.replaceChildren(head, glance,
    el('div', {class: 'card mono'}, `scene ${s.scene.path} · sha256 ${short(s.scene.actual_sha256)} · ${s.state}`), el('pre', {id: 'story-text'}, s.text),
    el('h3', {}, 'Page plan'), el('table', {}, ...Object.entries(s.pages).map(([id, p]) => el('tr', {}, el('td', {class: 'mono'}, id), el('td', {}, p.title), el('td', {}, p.scene),
      el('td', {}, ...p.dialogue.map(d => el('div', {}, el('b', {}, d.speaker + ': '), d.text)))))));
}

// ---- Write or edit the story yourself. Saving makes a new version to look at; you appoint it with one decision. ----
const idOf = (t, taken, stem) => { let b = (String(t || '').normalize('NFKD').replace(/[^A-Za-z0-9]+/g, '_').replace(/^_+|_+$/g, '').toUpperCase() || stem).slice(0, 40); if (!/^[A-Z0-9]/.test(b)) b = stem + '_' + b; let x = b, n = 2; while (taken.has(x)) x = `${b}_${n++}`; taken.add(x); return x; };
async function storyEditor(cur, from) {  // from: one of your saved versions to continue from (a proposal); otherwise the appointed story
  if (viewNow !== 'story') show('story', true); turn('story'); viewDirty = true; const box = $('#view-story'), m = from ? from.manifest : cur ? cur.manifest : {project_title: '', characters: [], scenes: []}, msg = el('div', {role: 'status'}), src = from ? from.id : cur && cur.version_id;
  const fileText = async rel => { if (!rel || !src) return ''; const res = await fetch(`/api/story/file?source=${encodeURIComponent(src)}&path=${encodeURIComponent(rel)}`); if (!res.ok) throw problem((await res.json().catch(() => ({}))).error || res.status); return res.text(); };
  // every id the story has ever used stays with what it meant: a new line never gets the id of a removed one
  const ever = new Set(); try { const all = await get('/api/story'); for (const mm of [cur && cur.manifest, m, ...(((all.versioned || {}).proposals) || []).map(x => x.manifest)].filter(Boolean)) { mm.characters.forEach(c => ever.add(c.id)); mm.scenes.forEach(x => { ever.add(x.id); (x.dialogue || []).forEach(d => ever.add(d.id)); }); } } catch (e) { /* the ids in the editor are still kept */ }
  const planned = new Set((m.page_plan || []).flatMap(x => [...(x.scenes || []), ...(x.dialogue || [])]));
  const field = (label, value, attrs = {}) => { const i = el(attrs.rows ? 'textarea' : 'input', {value: attrs.rows ? null : value || '', 'aria-label': label, placeholder: label, ...attrs}); if (attrs.rows) i.value = value || ''; return i; };
  const title = field('Title of the comic', m.project_title, {maxlength: 120, size: 50, id: 'story-title'}), premise = field('The premise in a few sentences (optional)', m.premise, {rows: 3, id: 'story-premise'}), synopsis = field('Synopsis (optional)', await fileText(m.synopsis), {rows: 6, id: 'story-synopsis'});
  const people = el('div', {class: 'ed-list', id: 'story-characters'}), scenes = el('div', {class: 'ed-list', id: 'story-scenes'});
  const chars = m.characters.map(c => ({...c})), scs = [];
  for (const sc of m.scenes.slice().sort((a, b) => a.order - b.order)) scs.push({...sc, text: await fileText(sc.content), dialogue: (sc.dialogue || []).map(d => ({...d}))});
  const speakers = () => chars.filter(c => c.id && c.name);
  const drawPeople = () => people.replaceChildren(...chars.map((c, k) => el('div', {class: 'ed-row', 'data-character': c.id || ''},
      field('Name', c.name, {size: 18, maxlength: 120, oninput: ev => { c.name = ev.target.value; }, onchange: ev => { if (!c.id && c.name.trim()) { c.id = idOf(c.name, new Set(chars.map(x => x.id).filter(Boolean)), 'C'); ev.target.parentNode.querySelector('.mono').textContent = c.id; } drawScenes(); }}),
      field('Role (optional)', c.role, {size: 16, oninput: ev => { c.role = ev.target.value; }}), field('Description (optional)', c.description, {size: 34, oninput: ev => { c.description = ev.target.value; }}),
      el('span', {class: 'mono muted small'}, c.id || 'new'),
      el('button', {class: 'ghost icon', 'aria-label': 'Remove ' + (c.name || 'this character'), onclick: () => { if (c.id && scs.some(sc => sc.dialogue.some(d => d.speaker === c.id))) { notice(`${c.name} speaks lines in the story, so they stay. Give those lines to someone else first.`, 'warn'); return; } chars.splice(k, 1); drawPeople(); viewTyped = true; drawScenes(); }}, '×'))),
    el('button', {class: 'ghost', onclick: () => { chars.push({id: '', name: ''}); drawPeople(); people.querySelector('.ed-row:last-of-type input').focus(); }}, '+ Add a character'));
  const lineIds = () => new Set(scs.flatMap(sc => sc.dialogue.map(d => d.id)).filter(Boolean));
  const drawScenes = () => scenes.replaceChildren(...scs.map((sc, k) => el('section', {class: 'card ed-scene', 'data-scene': sc.id || ''},
      el('div', {class: 'row'}, el('b', {class: 'mono'}, `${k + 1}.`), field('Scene title', sc.title, {size: 40, maxlength: 200, oninput: ev => { sc.title = ev.target.value; }}), el('span', {class: 'mono muted small'}, sc.id || 'new'), el('span', {class: 'grow'}),
        el('button', {class: 'ghost icon', 'aria-label': 'Move this scene earlier', disabled: k ? null : '', onclick: () => { [scs[k - 1], scs[k]] = [scs[k], scs[k - 1]]; viewTyped = true; drawScenes(); }}, '↑'), el('button', {class: 'ghost icon', 'aria-label': 'Move this scene later', disabled: k < scs.length - 1 ? null : '', onclick: () => { [scs[k + 1], scs[k]] = [scs[k], scs[k + 1]]; viewTyped = true; drawScenes(); }}, '↓'),
        el('button', {class: 'ghost icon', 'aria-label': 'Remove this scene', onclick: () => { if (planned.has(sc.id) || sc.dialogue.some(d => planned.has(d.id))) { notice('This scene is in the page plan of the story, so it stays here. Its pages are planned from it.', 'warn'); return; } scs.splice(k, 1); viewTyped = true; drawScenes(); }}, '×')),
      field('What happens (optional)', sc.text, {rows: 4, oninput: ev => { sc.text = ev.target.value; }}),
      el('div', {class: 'ed-lines'}, ...sc.dialogue.map((d, j) => el('div', {class: 'ed-row', 'data-line': d.id || ''},
        el('select', {'aria-label': 'Who says it', onchange: ev => { d.speaker = ev.target.value; }}, el('option', {value: ''}, 'Who says it?'), ...speakers().map(c => el('option', {value: c.id, selected: c.id === d.speaker}, c.name))),
        field('What they say', d.text, {size: 60, maxlength: 2000, oninput: ev => { d.text = ev.target.value; }}), el('span', {class: 'mono muted small'}, d.id || 'new'),
        el('button', {class: 'ghost icon', 'aria-label': 'Remove this line', onclick: () => { if (planned.has(d.id)) { notice('This line is in the page plan of the story, so it stays. You can change its words.', 'warn'); return; } sc.dialogue.splice(j, 1); viewTyped = true; drawScenes(); }}, '×'))),
        el('button', {class: 'ghost', disabled: speakers().length ? null : '', title: speakers().length ? '' : 'Add a character first', onclick: () => { sc.dialogue.push({id: '', speaker: (speakers()[0] || {}).id || '', text: ''}); drawScenes(); }}, '+ Add a line')))),
    el('button', {class: 'ghost', onclick: () => { scs.push({id: '', title: '', text: '', dialogue: []}); drawScenes(); }}, '+ Add a scene'));
  drawPeople(); drawScenes();
  const save = el('button', {class: 'primary', id: 'story-save'}, 'Save as a new version');
  save.onclick = async () => { msg.className = 'muted'; msg.textContent = '';
    const cids = new Set([...ever, ...chars.map(c => c.id), ...scs.map(x => x.id), ...lineIds()].filter(Boolean)); chars.forEach(c => { if (!c.id && c.name.trim()) c.id = idOf(c.name, cids, 'C'); });
    const sids = cids; scs.forEach((s, k) => { if (!s.id) s.id = idOf(`SC${String(k + 1).padStart(2, '0')}`, sids, 'SC'); });
    const dids = cids; scs.forEach(s => s.dialogue.forEach((d, j) => { if (!d.id) d.id = idOf(`${s.id}_D${String(j + 1).padStart(2, '0')}`, dids, 'D'); }));
    const body = {base_version: cur ? cur.version_id : null, from: from ? from.id : null, story: {project_title: title.value, premise: premise.value, synopsis: synopsis.value, notes: m.notes, page_plan: m.page_plan,
      characters: chars.filter(c => c.name).map(c => ({id: c.id, name: c.name, role: c.role, description: c.description})), scenes: scs.map((s, k) => ({id: s.id, order: k + 1, title: s.title, text: s.text, dialogue: s.dialogue.filter(d => (d.text || '').trim()).map(d => ({id: d.id, speaker: d.speaker, text: d.text}))}))}};
    try { const r = await task('story-draft', 'Saving the story', () => post('/human/story-draft', body), {button: save}); if (!r) return; notice(`Saved as version ${r.handoff_version}. Look at what changes, then appoint it.`, 'ok'); await story(); const p = document.querySelector(`[data-proposal="${r.proposal_id}"]`); if (p) p.scrollIntoView(); }
    catch (e) { tell(msg, e, 'Not saved: '); } };
  box.replaceChildren(el('div', {class: 'view-head'}, el('div', {}, el('div', {class: 'ov-label'}, 'Story'), el('h2', {}, cur ? 'Edit the story' : 'Write the story'), el('p', {class: 'lead'}, 'Saving makes a new version beside the current one. Nothing changes for your pages until you appoint it; every earlier version is kept.')),
      el('div', {class: 'actions'}, el('button', {class: 'ghost', onclick: () => story()}, 'Cancel'), save)),
    el('div', {class: 'card'}, el('h3', {}, 'The comic'), title, el('div', {class: 'ed-gap'}), premise, el('div', {class: 'ed-gap'}), synopsis),
    el('div', {class: 'card'}, el('h3', {}, 'Characters'), people),
    el('h3', {}, 'Scenes, in reading order'), scenes, msg, el('div', {class: 'row'}, save));
}
let docOpen = null, docType = '', docSearch = '';
const DOC_TYPES = {SCENE_SCRIPT: 'Scene script', STORY_BIBLE: 'Story bible', OUTLINE: 'Outline', SCENE_MAP: 'Scene map', PAGE_MAP: 'Page map', PAGE_DIRECTION: 'Page direction', PROJECT_DOCUMENT: 'Project document', NOTE: 'Note', CANON: 'Canon'};
async function documentsView(open) {  // the Library: every document and every version of it; read, compare, write a new version, make one current
  if (open !== undefined) docOpen = open;
  const t = turn('documents'), box = $('#view-documents'); let list; try { list = await get('/api/documents'); if (t !== turns.documents) return; viewDirty = false; viewTyped = false; } catch (e) { const m = el('div'); tell(m, e, 'The Library cannot be read now: '); box.replaceChildren(el('h2', {}, 'Library'), m); return; }
  const listBox = el('div', {class: 'lib-list', id: 'documents'}), readBox = el('div', {class: 'lib-read'});
  const drawList = () => { const q = docSearch.trim().toLowerCase(), shown = list.filter(d => (!docType || d.type === docType) && (!q || `${d.id} ${d.title || ''} ${d.type || ''}`.toLowerCase().includes(q)));
    listBox.replaceChildren(...(list.length ? [] : [el('div', {class: 'empty-state small'}, el('p', {}, 'No documents yet: scripts, the story bible, outlines, page maps and notes live here.'), el('button', {class: 'primary', onclick: () => newDocument()}, 'Write the first one'))]),
      ...(list.length && !shown.length ? [el('p', {class: 'muted small'}, 'No document matches what you chose to show.')] : []),
      ...shown.map(d => el('div', {class: 'card lib-doc' + (d.id === docOpen ? ' sel' : ''), 'data-document': d.id, role: 'button', tabindex: '0', 'aria-current': d.id === docOpen ? 'true' : null, onclick: () => documentsView(d.id), onkeydown: ev => { if (ev.key === 'Enter' || ev.key === ' ') { ev.preventDefault(); documentsView(d.id); } }},
        el('div', {class: 'dcard-kind'}, DOC_TYPES[d.type] || d.type || ''), el('h3', {}, d.title || d.problem || d.id),
        el('div', {class: 'muted small'}, d.current ? `Current: ${d.current_label}${d.current_by === 'IMPORTED_LABEL' ? ' (imported label)' : ''}` : 'No current version yet', ` · ${d.versions ?? 0} version${d.versions === 1 ? '' : 's'}`)))); };
  const typeSel = el('select', {'aria-label': 'Show documents of a type', onchange: ev => { docType = ev.target.value; drawList(); }}, el('option', {value: ''}, 'All kinds'), ...Object.entries(DOC_TYPES).map(([k, t]) => el('option', {value: k, selected: k === docType}, t)));
  const search = el('input', {type: 'search', placeholder: 'Find a document', 'aria-label': 'Find a document', value: docSearch, oninput: ev => { docSearch = ev.target.value; drawList(); }});
  box.replaceChildren(el('div', {class: 'view-head'}, el('div', {}, el('div', {class: 'ov-label'}, 'Library'), el('h2', {}, 'Documents'), el('p', {class: 'lead'}, 'Scripts, the story bible, maps, notes and CANON. Every version is kept; writing makes a new one, and you choose which is current.')),
      el('div', {class: 'actions'}, el('button', {class: 'primary', id: 'document-new', onclick: () => newDocument()}, 'New document'))),
    el('div', {class: 'toolbar'}, typeSel, search), el('div', {class: 'lib'}, listBox, readBox));
  drawList();
  if (!docOpen) { readBox.append(el('p', {class: 'muted'}, list.length ? 'Choose a document to read it.' : '')); return; }
  const d = await get('/api/document?id=' + encodeURIComponent(docOpen)), msg = el('div', {role: 'status'}), text = el('pre', {class: 'document-text'}), diff = el('pre', {class: 'document-diff'}), which = el('p', {class: 'muted small'});
  const cur = d.current && d.current.version_id;
  const readVersion = async v => { const t = await get(`/api/document/text?id=${encodeURIComponent(d.id)}&version=${v.version_id}`); text.textContent = t.text; edit.value = t.text; base = v; label.value = ''; which.textContent = `Showing ${v.label}${v.current ? ' (current)' : ''}.`;
    diff.textContent = cur && cur !== v.version_id ? (await get(`/api/document/diff?id=${encodeURIComponent(d.id)}&from=${cur}&to=${v.version_id}`)).diff.join('\n') : ''; diffBox.hidden = !diff.textContent; };
  let base = null; const edit = el('textarea', {class: 'document-edit', rows: '16', 'aria-label': 'the text of the new version'}), label = el('input', {placeholder: 'name of the new version, for example v0.20', 'aria-label': 'version label', size: 30});
  const save = el('button', {class: 'primary', onclick: async () => { msg.textContent = ''; try { const r = await human('/human/document-version', {id: d.id, base_version: base && base.version_id, label: label.value, text: edit.value}); notice(`Saved as ${r.label}. It is not current until you make it current.`, 'ok'); documentsView(); } catch (e) { tell(msg, e, 'Not saved: '); } }}, 'Save as a new version');
  const versions = d.versions.map(v => el('tr', {'data-version': v.version_id}, el('td', {}, el('b', {}, v.label)), el('td', {}, v.current ? el('span', {class: 'st approved'}, 'Current') : ''), el('td', {class: 'muted'}, v.author === 'HUMAN' ? 'you' : v.author), el('td', {class: 'muted small'}, (v.source || {}).kind || ''), el('td', {class: 'muted small'}, v.historical_label || ''),
    el('td', {}, el('button', {class: 'ghost', onclick: () => readVersion(v)}, 'Read')), el('td', {}, v.current && d.current.by === 'HUMAN_DECISION' ? '' : el('div', {class: 'row'},
      el('button', {class: 'primary doc-appoint', onclick: async () => { msg.textContent = ''; try { await human('/human/decide', {kind: 'DOCUMENT_APPOINT', arguments: {document: d.id, version_id: v.version_id}}); notice(`${v.label} is now the current version of “${d.title}”.`, 'ok'); documentsView(d.id); } catch (e) { tell(msg, e, 'Not appointed: '); } }}, v.current ? 'Confirm as current' : 'Make current'),
      el('button', {class: 'ghost doc-later', title: 'Put it in the Inbox, to decide later or together with other decisions', onclick: async () => { msg.textContent = ''; try { const r = await human('/human/document-appoint-request', {id: d.id, version_id: v.version_id}); notice('Added to your Inbox. Nothing is decided yet.', 'ok', el('button', {class: 'ghost', onclick: () => { location.hash = 'decision=' + r.id; show('decisions', true); }}, 'Open')); } catch (e) { tell(msg, e); } }}, 'Decide later')))));
  const diffBox = el('div', {hidden: ''}, el('h4', {}, 'Changes from the current version'), diff);
  readBox.append(el('section', {class: 'card', 'data-document-open': d.id}, el('div', {class: 'dcard-kind'}, DOC_TYPES[d.type] || d.type), el('h3', {}, d.title),
    el('p', {class: 'muted'}, d.current ? `Current: ${(d.versions.find(v => v.current) || {}).label}${d.current.by === 'IMPORTED_LABEL' ? ' — an imported label, not your decision yet' + (d.current.decision_ref ? ` (${d.current.decision_ref})` : '') : ''}` : 'No version is current yet.'),
    which, text, diffBox, more('Write a new version', el('p', {class: 'muted small'}, 'Starts from the version you are reading. The earlier version stays as it is.'), edit, el('div', {class: 'row'}, label, save)),
    el('h4', {}, `Versions (${d.versions.length})`), el('table', {}, el('tr', {}, ...['Version', '', 'By', 'Source', 'Historical label', '', ''].map(h => el('th', {}, h))), ...versions), msg));
  const show1 = d.versions.find(v => v.current) || d.versions[d.versions.length - 1]; if (show1) await readVersion(show1); else { edit.value = ''; which.textContent = 'This document has no version yet. Write the first one below.'; }
}
async function newDocument() {
  if (viewNow !== 'documents') show('documents', true); turn('documents'); viewDirty = true; const box = $('#view-documents'), msg = el('div', {role: 'status'});
  const title = el('input', {id: 'doc-new-title', size: 44, maxlength: 160, placeholder: 'Title', 'aria-label': 'Title'}), id = el('input', {id: 'doc-new-id', size: 24, placeholder: 'ID (from the title)', 'aria-label': 'Document id (capital letters, digits and _; it never changes)'});
  const type = el('select', {id: 'doc-new-type', 'aria-label': 'Kind of document'}, ...Object.entries(DOC_TYPES).map(([k, t]) => el('option', {value: k, selected: k === 'NOTE'}, t)));
  const cat = el('select', {id: 'doc-new-category', 'aria-label': 'CANON area', hidden: ''}, ...['STORY', 'CHARACTERS', 'SYSTEMS', 'WORLD', 'VISUAL'].map(c => el('option', {value: c}, c.charAt(0) + c.slice(1).toLowerCase())));
  const text = el('textarea', {id: 'doc-new-text', rows: 16, 'aria-label': 'The text (optional)', placeholder: 'The text (optional; Markdown or plain text)'}), label = el('input', {id: 'doc-new-label', size: 12, value: 'v1', 'aria-label': 'Name of the first version'});
  let typed = false; id.oninput = () => { typed = true; }; title.oninput = () => { if (!typed) id.value = idOf(title.value, new Set(), 'DOC').replace(/^[^A-Z]+/, 'DOC_').slice(0, 48); }; type.onchange = () => { cat.hidden = type.value !== 'CANON'; };
  const go = el('button', {class: 'primary', id: 'doc-new-create'}, 'Create the document');
  go.onclick = async () => { msg.textContent = ''; try { const r = await task('document-new', 'Creating the document', () => post('/human/document-new', {id: id.value.trim(), type: type.value, title: title.value.trim(), text: text.value, label: label.value.trim() || 'v1', ...(type.value === 'CANON' ? {category: cat.value} : {})}), {button: go}); if (!r) return; notice(`“${title.value.trim()}” is in the Library. No version is current until you make one current.`, 'ok'); documentsView(id.value.trim()); } catch (e) { tell(msg, e, 'Not created: '); } };
  box.replaceChildren(el('div', {class: 'view-head'}, el('div', {}, el('div', {class: 'ov-label'}, 'Library'), el('h2', {}, 'New document'))),
    el('div', {class: 'card'}, el('div', {class: 'row'}, title, type, cat, id), el('div', {class: 'ed-gap'}), text, el('div', {class: 'row'}, el('span', {class: 'muted small'}, 'First version:'), label, go, el('button', {class: 'ghost', onclick: () => documentsView()}, 'Cancel')), msg));
  title.focus();
}

const ARCHIVE_WORDS = {STORY: 'Story', VISUAL_STYLE: 'Visual style', CHARACTER: 'Characters', CONCEPT_ART: 'Concept art', ARTWORK_ALTERNATIVE: 'Artwork alternatives', DECISION: 'Decisions', MILESTONE: 'Milestones'};
async function archiveView(box, filter = {}) {  // the Creative Archive: historical material, never creative authority; only you curate it
  const msg = el('p', {class: 'muted', id: 'archive-msg'}); let a;
  const qs = new URLSearchParams({...(filter.category ? {category: filter.category} : {}), ...(filter.collection ? {collection: filter.collection} : {}), ...(filter.excluded ? {show_excluded: '1'} : {})});
  try { a = await get('/api/archive?' + qs); } catch (e) { box.replaceChildren(el('h2', {}, 'Creative Archive'), el('p', {class: 'bad'}, 'The archive cannot be read: ' + e.message)); return; }
  const act = async (body, again = filter) => { try { await human('/human/archive', body); archiveView(box, again); } catch (e) { tell(msg, e, 'Not recorded: '); } };
  const cat = el('select', {id: 'archive-category'}, el('option', {value: ''}, 'All'), ...a.categories.map(c => el('option', {value: c, selected: c === filter.category}, ARCHIVE_WORDS[c] || c)));
  const coll = el('input', {id: 'archive-collection', size: 14, placeholder: 'collection', value: filter.collection || ''}), exc = el('input', {type: 'checkbox', id: 'archive-excluded', checked: !!filter.excluded});
  const refilter = () => archiveView(box, {category: cat.value || null, collection: coll.value.trim() || null, excluded: exc.checked}); cat.onchange = refilter; exc.onchange = refilter; coll.onchange = refilter;
  const kc = el('select', {id: 'archive-keep-category'}, ...a.categories.map(c => el('option', {value: c}, ARCHIVE_WORDS[c] || c))), kt = el('input', {id: 'archive-keep-title', size: 30, maxlength: 160, placeholder: 'title'});
  const ki = el('input', {id: 'archive-keep-items', size: 36, placeholder: 'items: WO-…, DR-…, DOC:NAME@version, PAGE:…, assets/…png'}), kr = el('input', {id: 'archive-keep-rationale', size: 30, maxlength: 4000, placeholder: 'why (your words, optional)'}), krt = el('input', {id: 'archive-keep-rights', size: 24, maxlength: 1000, placeholder: 'source and rights (optional)'});
  const picture = i => i.kind === 'IMAGE' ? el('span', {class: 'arch-pic'}, el('a', {href: '/asset?path=' + encodeURIComponent(i.path), target: '_blank'}, el('img', {src: '/asset?path=' + encodeURIComponent(i.path), alt: i.name || '', loading: 'lazy', style: 'max-height:140px;max-width:180px;margin:2px'})), el('a', {class: 'ghost-link small', href: '/asset?path=' + encodeURIComponent(i.path), download: ((i.name || 'archive picture') + '').replace(/[^A-Za-z0-9 ._-]+/g, '') + (/\.(png|jpe?g)$/i.test(i.name || '') ? '' : '.' + i.path.split('.').pop())}, 'Download')) : el('span', {class: 'mono'}, `${i.kind.toLowerCase().replace('_', ' ')} ${i.id || i.document || i.page || ''}${i.label ? ' ' + i.label : ''} `);
  const card = x => { const note = el('input', {class: 'archive-note', size: 26, maxlength: 4000, placeholder: 'note'}), into = el('input', {class: 'archive-into', size: 12, placeholder: 'MAKING_OF'});
    return el('section', {class: 'card', 'data-archive': x.id}, el('h4', {}, x.title), el('div', {class: 'mono muted'}, `${x.id} · ${ARCHIVE_WORDS[x.category] || x.category} · ${x.status} · ${x.at ? new Date(x.at * 1000).toISOString().slice(0, 16).replace('T', ' ') : ''}${x.excluded ? ' · EXCLUDED' : ''}${x.collections.length ? ' · in ' + x.collections.join(', ') : ''}`),
      x.requested ? el('p', {class: 'muted'}, 'Kept by an agent at your request (your words as the agent passed them on; the Studio cannot verify them): ', el('q', {}, x.requested.claimed_human_instruction)) : x.kept_by === 'AGENT_NO_REQUEST_RECORDED' ? el('p', {class: 'muted'}, 'Kept by an agent; no request from you was recorded.') : '',
      x.brief ? el('p', {}, 'Brief: ', el('q', {}, x.brief)) : '', ...(x.rationale || []).map(r => el('p', {}, 'Your words (' + r.source + '): ', el('q', {}, r.text))), x.summary ? el('p', {}, 'Your summary: ', el('q', {}, x.summary)) : '',
      x.agent_record ? more('Written by an agent', el('pre', {style: 'white-space:pre-wrap'}, x.agent_record.text)) : '', x.rights ? el('p', {class: 'muted'}, 'Source and rights: ' + x.rights) : '',
      el('div', {}, ...x.items.map(picture)), ...(x.problems || []).map(p => el('div', {class: 'bad'}, p)), ...x.notes.map(n => el('div', {class: 'muted'}, `${n.by === 'HUMAN' ? 'Your note' : n.requested ? 'Note written by an agent at your request' : 'Note written by an agent'}: ${n.text}`)),
      el('div', {class: 'row'}, note, el('button', {class: 'archive-add-note', onclick: () => act({operation: 'NOTE', target: x.id, text: note.value})}, 'Add note'), ' ', into, el('button', {class: 'archive-collect', onclick: () => act({operation: 'COLLECT', target: x.id, collection: into.value.trim()})}, 'Add to collection'),
        ...x.collections.map(c => el('button', {class: 'archive-uncollect', onclick: () => act({operation: 'UNCOLLECT', target: x.id, collection: c})}, 'Take out of ' + c)),
        el('button', {class: x.excluded ? 'archive-include' : 'archive-exclude', onclick: () => act({operation: x.excluded ? 'INCLUDE' : 'EXCLUDE', target: x.id})}, x.excluded ? 'Include again' : 'Exclude'))); };
  box.replaceChildren(el('h2', {}, 'Creative Archive'), el('p', {class: 'muted'}, a.note + ' Kept by default; nothing here is published.'), ...(a.problems || []).map(p => el('div', {class: 'bad'}, p)),
    el('div', {class: 'card row'}, el('b', {}, a.automatic ? 'Automatic archiving is on.' : 'Automatic archiving is off.'), ' ', el('button', {id: 'archive-setting', onclick: () => act({operation: 'SETTING', automatic: !a.automatic})}, a.automatic ? 'Switch off' : 'Switch on'),
      el('span', {class: 'muted'}, a.automatic ? ' Off: nothing more is taken automatically and agents add nothing; what is archived stays, and you can still keep items.' : ' On: significant creative history is taken automatically again, from now on.')),
    el('div', {class: 'card row'}, 'Show: ', cat, ' ', coll, ' ', el('label', {}, exc, ' also excluded'), Object.keys(a.collections).length ? el('span', {class: 'muted'}, ' Collections: ' + Object.entries(a.collections).map(([k, v]) => `${k} (${v})`).join(', ')) : ''),
    more('Keep something by hand', el('div', {class: 'row'}, kc, ' ', kt, ' ', ki, ' ', kr, ' ', krt, ' ', el('button', {id: 'archive-keep', onclick: () => act({operation: 'KEEP', category: kc.value, title: kt.value, items: ki.value, rationale: kr.value.trim() || null, rights: krt.value.trim() || null})}, 'Keep'))),
    msg, a.entries.length ? '' : el('p', {class: 'muted'}, 'Nothing archived yet.'), el('div', {class: 'arch-grid'}, ...a.entries.slice(0, 300).map(card)));
}
async function historyView() {  // read only: evidence of earlier decisions, never a Studio decision
  const arch = el('div', {id: 'creative-archive'}); archiveView(arch);
  const h = await get('/api/history');
  const rel = e => (e.relations || []).map(r => `${r.type} ${r.target}`).join(', ');
  $('#view-history').replaceChildren(arch, el('h2', {}, 'History — ' + h.label),
    el('p', {class: 'muted'}, h.note),
    ...(h.problems || []).map(p => el('div', {class: 'bad'}, `${p.problem}: ${p.file || p.record}`)),
    h.subjects.length ? '' : el('p', {class: 'muted'}, 'No historical evidence has been brought into this comic.'),
    ...h.subjects.map(s => el('div', {class: 'card', 'data-subject': `${s.type}:${s.id}`}, el('h3', {}, `${s.type} ${s.id}`),
      ...s.entries.map(e => el('div', {class: 'history-entry'}, el('b', {}, e.historical_label), el('span', {class: 'tag'}, e.label),
        el('div', {class: 'mono'}, `${e.kind}${e.role ? ' · role ' + e.role : ''} · ${e.authority_status}${e.decision_ref ? ' (' + e.decision_ref + ')' : ''} · evidence ${e.evidence_status}${e.shared ? ' · shared with ' + e.subjects.filter(x => !(x.type === s.type && x.id === s.id)).map(x => x.id).join(', ') : ''}`),
        rel(e) ? el('div', {class: 'mono muted'}, rel(e)) : '', e.note ? el('div', {class: 'muted'}, e.note) : '')),
      ...s.chains.map(c => el('div', {class: 'mono'}, `Event chain ${c.id}: ${c.events} event(s), verified · ${c.labels.filter(Boolean).slice(-1)[0] || ''} · ${c.label}`)),
      ...s.draft_histories.map(d => el('div', {class: 'mono'}, `Draft history ${d.id}: ${d.steps} step(s), ${d.snapshots} snapshot(s), verified · ${d.label}`)))),
    h.open_questions.length ? el('h3', {}, 'Open questions') : '', ...h.open_questions.map(q => el('div', {class: 'mono'}, `${q.history || q.evidence || q.chain || q.draft_history || q.provenance || ''}: ${q.question}`)));
}

// ---- Visuals: characters, groups, places and props, and the pictures that define them ----
let visOpen = null, visKind = '', visSearch = '';
const KIND_WORDS = {CHARACTER: 'Character', GROUP: 'Group', LOCATION: 'Place', PROP: 'Prop'};
const REF_ROLES = [['IDENTITY', 'Identity (who it is)'], ['DESIGN', 'Design'], ['LOOK', 'A look (clothes, age, mood)'], ['STYLE', 'Style'], ['CONTINUITY', 'Continuity'], ['GENERATION', 'For image work'], ['IDEA', 'Just an idea']];
const cover = x => { const a = x.assets.filter(a => a.current !== false); return a.find(a => /SELECTED|APPROVED/.test(a.effective_status || '')) || a[0] || null; };
const assetSrc = a => a.key ? '/provider-asset?key=' + encodeURIComponent(a.key) : '/asset?path=' + encodeURIComponent(a.path);
async function masters() {
  const t = turn('masters'), box = $('#view-masters'); let m; try { m = await get('/api/masters'); if (t !== turns.masters) return; viewDirty = false; viewTyped = false; } catch (e) { const t = el('div'); tell(t, e, 'Visuals cannot be read now: '); box.replaceChildren(el('h2', {}, 'Visuals'), t); return; }
  const msg = el('p', {id: 'masters-msg', class: 'muted', role: 'status'}), grid = el('div', {class: 'vis-grid'}), detail = el('div', {id: 'vis-detail'});
  const ask = (x, a, ruling, box, later) => async () => { const reason = box.value.trim();
    try {
      if (later) { const r = await human('/human/reference-ruling-request', {entity: x.id, sha256: a.sha256, role: a.role || '', ruling, reason}); notice('Added to your Inbox. Nothing is decided yet.', 'ok', el('button', {class: 'ghost', onclick: () => { location.hash = '#decision=' + r.id; show('decisions', true); }}, 'Open')); return; }
      await human('/human/decide', {kind: 'REFERENCE_RULING', arguments: {entity: x.id, sha256: a.sha256, role: a.role || '', ruling, reason}}); notice('Your ruling is recorded.', 'ok'); masters();
    } catch (e) { tell(msg, e, later ? 'Not added: ' : 'Not recorded: '); } };
  const drawGrid = () => { const q = visSearch.trim().toLowerCase(), shown = m.masters.filter(x => (!visKind || x.kind === visKind) && (!q || `${x.id} ${x.name} ${x.description || ''} ${x.role || ''}`.toLowerCase().includes(q)));
    grid.replaceChildren(...(m.masters.length ? [] : [el('div', {class: 'empty-state'}, el('h3', {}, 'No characters, places or props yet'), el('p', {class: 'muted'}, 'Add the first one, then give it pictures: your own designs, sketches or references.'), el('button', {class: 'primary', onclick: () => newEntity('CHARACTER')}, 'New character'))]),
      ...(m.masters.length && !shown.length ? [el('p', {class: 'muted'}, 'Nothing matches what you chose to show.')] : []),
      ...shown.map(x => { const c = cover(x); return el('button', {class: 'vis-card' + (x.id === visOpen ? ' sel' : ''), 'data-master': x.id, 'aria-pressed': x.id === visOpen ? 'true' : 'false', onclick: () => { visOpen = x.id; drawGrid(); drawDetail(); detail.scrollIntoView({block: 'nearest'}); }},
        el('span', {class: 'vis-cover'}, c ? el('img', {src: assetSrc(c), alt: '', loading: 'lazy'}) : el('span', {}, (x.name || '?').slice(0, 1))), el('b', {}, x.name), el('span', {class: 'muted small'}, `${KIND_WORDS[x.kind] || x.kind} · ${x.assets.length} picture${x.assets.length === 1 ? '' : 's'}`)); })); };
  const drawDetail = () => { const x = m.masters.find(y => y.id === visOpen); if (!x) { detail.replaceChildren(); return; }
    const role = el('select', {'aria-label': 'What the picture is for'}, ...REF_ROLES.map(([k, t]) => el('option', {value: k}, t))), label = el('input', {size: 22, maxlength: 120, placeholder: 'name of the picture (optional)', 'aria-label': 'name of the picture'});
    const file = el('input', {type: 'file', hidden: '', accept: 'image/png,image/jpeg', onchange: async () => { const f = file.files[0]; if (!f) return;
      try { const r = await task('reference-upload', 'Adding the picture', async () => { const q = new URLSearchParams({entity: x.id, role: role.value, name: ((nm, ext) => ('picture ' + nm.slice(0, nm.length - ext.length)).slice(0, 70) + ext)(f.name.replace(/[^A-Za-z0-9 ._-]/g, '_'), (f.name.match(/\.[A-Za-z]{3,4}$/) || [''])[0].toLowerCase()), ...(label.value.trim() ? {label: label.value.trim()} : {})});
          const res = await fetch('/human/reference-upload?' + q, {method: 'POST', headers: {'Content-Type': 'application/octet-stream', 'X-Session': window.STUDIO_SESSION}, body: f}); const j = await res.json(); if (!res.ok) throw problem(j.error || res.status); return j; }); if (!r) return;
        notice(`The picture is added to ${x.name} as a candidate. Rule on it when you are ready.`, 'ok'); masters(); } catch (e) { tell(msg, e, 'Not added: '); } }});
    detail.replaceChildren(el('section', {class: 'card vis-detail', 'data-master': x.id}, el('div', {class: 'view-head'}, el('div', {}, el('div', {class: 'dcard-kind'}, KIND_WORDS[x.kind] || x.kind, x.role ? ' · ' + x.role : ''), el('h3', {class: 'vis-name'}, x.name), x.description ? el('p', {}, x.description) : ''),
        el('div', {class: 'actions'}, role, label, el('button', {class: 'primary', id: 'reference-add', onclick: () => file.click()}, 'Add a picture…'), file, el('button', {class: 'ghost', onclick: () => askCodex(`Comic: ${$('#project').textContent}\n${KIND_WORDS[x.kind] || x.kind}: ${x.name} (library id ${x.id}), ${x.assets.length} picture(s)`, x.name)}, 'Ask AI Assistant…'))),
      el('div', {class: 'muted small'}, `${x.id} · ${x.state}${x.members ? ' · members: ' + x.members.join(', ') : ''} · on pages: ${x.assigned_pages.join(', ') || 'none yet'}`),
      x.roles && x.roles.length ? el('div', {class: 'mono small', 'data-roles': x.id}, 'Roles: ' + x.roles.map(r => `${r.role} ${r.status}${r.files > 1 ? ' ×' + r.files : ''}`).join(' · ')) : '',
      ...(x.issues || []).map(i => el('div', {class: 'bad'}, i)),
      ...(x.related_sources || []).map(r => r.problem ? el('div', {class: 'bad'}, 'A related source cannot be read: ' + r.problem) : el('details', {class: 'related-source'}, el('summary', {}, `${r.document} ${r.label} · ${r.heading}${r.version_is_current ? '' : ' (not the CURRENT version)'}${r.intact ? '' : ' · CHANGED'}`), el('pre', {style: 'white-space:pre-wrap'}, r.text || ''))),
      x.assets.length ? el('div', {class: 'vis-refs'}, ...x.assets.map(a => el('figure', {'data-file': a.sha256, class: 'vis-ref'}, el('a', {href: assetSrc(a), target: '_blank', rel: 'noopener'}, el('img', {class: 'art', alt: `${x.name}${a.role ? ', ' + a.role.toLowerCase() : ''}`, loading: 'lazy', src: assetSrc(a)})), el('a', {class: 'ghost-link small', href: assetSrc(a), download: `${x.name} ${(a.label || a.role || 'picture')}.${(a.path || 'x.png').split('.').pop()}`.replace(/[^A-Za-z0-9 ._-]+/g, '')}, 'Download'),
        el('figcaption', {}, el('div', {}, el('b', {}, a.label || (a.role ? a.role.charAt(0) + a.role.slice(1).toLowerCase() : 'Picture')), ' ', a.effective_status ? el('span', {class: 'st ' + (/APPROVED|SELECTED/.test(a.effective_status) ? 'approved' : /REJECTED/.test(a.effective_status) ? 'problem' : 'draft')}, a.effective_status.toLowerCase()) : ''),
          el('div', {class: 'muted small'}, `${a.current ? '' : 'CHANGED · '}${a.slot_current ? 'latest choice for ' + a.role.toLowerCase() : ''}`),
          a.ruling ? el('div', {class: 'muted small'}, `your ruling: ${a.ruling.ruling.toLowerCase()}${a.ruling.note ? ' — ' + a.ruling.note : ''}`) : a.authority ? el('div', {class: 'muted small'}, `imported label, not your decision yet${a.authority.decision_ref ? ' — ' + a.authority.decision_ref : ''}`) : '',
          a.style_ruling ? el('div', {class: 'muted small'}, 'style: ' + a.style_ruling.replace('STYLE_', '').toLowerCase()) : '',
          a.provenance ? el('div', {class: 'muted small'}, `from ${a.provenance.page} ${a.provenance.panel}${a.provenance.selected_version ? ' (approved version)' : ''}`) : '',
          a.shared_with && a.shared_with.length ? el('div', {class: 'muted small'}, 'also for ' + a.shared_with.join(', ')) : '',
          a.role ? ((box, later) => el('div', {class: 'vis-rule'}, el('div', {class: 'row'}, ...[['Approve', 'APPROVE'], ['Select', 'SELECT'], ['Reject', 'REJECT']].map(([t, r]) => el('button', {class: 'ruling-' + r.toLowerCase(), onclick: ev => ask(x, a, r, box, later.checked)(ev)}, t))),
            el('div', {class: 'row'}, ...[['Fits the style', 'STYLE_COMPATIBLE'], ['Does not fit', 'STYLE_INCOMPATIBLE']].map(([t, r]) => el('button', {class: 'ghost ruling-' + r.toLowerCase(), onclick: ev => ask(x, a, r, box, later.checked)(ev)}, t))), box, el('label', {class: 'small muted'}, later, ' Decide later (Inbox)')))(el('input', {class: 'ruling-reason', size: 18, maxlength: 200, placeholder: 'reason (optional)', 'aria-label': 'reason (optional)'}), el('input', {type: 'checkbox', class: 'ruling-later'})) : '')))) : el('p', {class: 'muted'}, 'No pictures yet. Add your own designs, sketches or references.'))); };
  const kindSel = el('select', {'aria-label': 'Show', onchange: ev => { visKind = ev.target.value; drawGrid(); }}, el('option', {value: ''}, 'Everything'), ...Object.entries(KIND_WORDS).map(([k, t]) => el('option', {value: k, selected: k === visKind}, t + 's')));
  const search = el('input', {type: 'search', placeholder: 'Find a character, place or prop', 'aria-label': 'Find a character, place or prop', value: visSearch, oninput: ev => { visSearch = ev.target.value; drawGrid(); }});
  box.replaceChildren(el('div', {class: 'view-head'}, el('div', {}, el('div', {class: 'ov-label'}, 'Visuals'), el('h2', {}, 'Characters, places and props'), el('p', {class: 'lead'}, 'The pictures that define them. You rule on each one: approve, select or reject it for its role, or say whether it fits the style. A rejected picture is never given to a work order.')),
      el('div', {class: 'actions'}, el('button', {class: 'primary', id: 'character-new', onclick: () => newEntity('CHARACTER')}, 'New character'), el('button', {id: 'library-new', onclick: () => newEntity('LOCATION')}, 'New place, prop or group'), el('button', {class: 'ghost', id: 'creative-new', onclick: () => creativeExperiment(m)}, 'Creative experiment…'))),
    el('div', {class: 'toolbar'}, kindSel, search, el('span', {class: 'mono muted small'}, m.catalog ? `catalog ${m.catalog.path} · ${short(m.catalog.actual_sha256)}` : (m.note || ''))), msg, grid, detail);
  if (!visOpen && m.masters.length) visOpen = m.masters[0].id; drawGrid(); drawDetail();
}
async function newEntity(kind) {
  if (viewNow !== 'masters') show('masters', true); await masters(); viewDirty = true;  // drawn now; an earlier drawing of the view stops; the form holds the view
  const box = $('#vis-detail') || $('#view-masters'), msg = el('div', {role: 'status'});
  const k = el('select', {'aria-label': 'What it is'}, ...Object.entries(KIND_WORDS).map(([v, t]) => el('option', {value: v, selected: v === kind}, t)));
  const name = el('input', {size: 30, maxlength: 120, placeholder: 'Name', 'aria-label': 'Name'}), id = el('input', {size: 20, placeholder: 'ID (from the name)', 'aria-label': 'ID (capital letters, digits and _; it never changes)'}), role = el('input', {size: 20, placeholder: 'Role in the story (optional)', 'aria-label': 'Role in the story (optional)', hidden: kind === 'CHARACTER' ? null : ''});
  const desc = el('textarea', {rows: 3, placeholder: 'Description (optional)', 'aria-label': 'Description (optional)'}), members = el('input', {size: 30, placeholder: 'members: character ids, comma-separated', 'aria-label': 'Members of the group', hidden: kind === 'GROUP' ? null : ''});
  let typed = false; id.oninput = () => { typed = true; }; name.oninput = () => { if (!typed) id.value = idOf(name.value, new Set(), 'X').slice(0, 40); }; k.onchange = () => { members.hidden = k.value !== 'GROUP'; role.hidden = k.value !== 'CHARACTER'; };
  const go = el('button', {class: 'primary', id: 'entity-create'}, 'Add it');
  go.onclick = async () => { msg.textContent = ''; try { const c = k.value === 'CHARACTER'; await human(c ? '/human/character-new' : '/human/library-new', c ? {id: id.value.trim(), name: name.value.trim(), role: role.value, description: desc.value} : {id: id.value.trim(), kind: k.value, name: name.value.trim(), description: desc.value, members: members.value}); visOpen = id.value.trim(); notice(`${name.value.trim()} is in the library. Add pictures when you like.`, 'ok'); masters(); } catch (e) { tell(msg, e, 'Not added: '); } };
  box.replaceChildren(el('section', {class: 'card'}, el('h3', {}, 'New in the library'), el('div', {class: 'row'}, k, name, id, role, members), el('div', {class: 'ed-gap'}), desc, el('div', {class: 'row'}, go, el('button', {class: 'ghost', onclick: () => masters()}, 'Cancel')), msg));
  name.focus();
}
function creativeExperiment(m) {  // prepare an image work order for Codex: designs, styles, concept art. Preparing authorizes nothing.
  viewDirty = true; const box = $('#vis-detail'), msg = el('div', {role: 'status'});
  const purpose = el('select', {'aria-label': 'What the images are for'}, ...[['CONCEPT', 'Concept art'], ['STYLE', 'A style'], ['CHARACTER', 'A character'], ['IDENTITY_MASTER', 'A character identity'], ['LOCATION', 'A place'], ['PROP', 'A prop'], ['OTHER', 'Something else']].map(([v, t]) => el('option', {value: v}, t)));
  const subject = el('select', {'aria-label': 'About (optional)'}, el('option', {value: ''}, 'About nothing in particular'), ...m.masters.map(x => el('option', {value: x.id, selected: x.id === visOpen}, x.name)));
  const brief = el('textarea', {rows: 4, maxlength: 2000, placeholder: 'The brief, in your words: what to try, what to avoid', 'aria-label': 'The brief'});
  const go = el('button', {class: 'primary'}, 'Prepare the work order');
  go.onclick = async () => { msg.textContent = ''; if (!brief.value.trim()) { msg.className = 'muted'; msg.textContent = 'Write the brief first.'; return; }
    try { await human('/human/work-order', {operation: 'PREPARE', work_operation: 'CREATIVE_IMAGE', page: null, purpose: purpose.value, ...(subject.value ? {subject: subject.value} : {}), note: brief.value.trim()}); notice('Prepared. It is not authorized yet: look at it under Work orders, then authorize it if you want Codex to do it.', 'ok', el('button', {class: 'ghost', onclick: () => show('orders', true)}, 'Open work orders')); masters(); }
    catch (e) { tell(msg, e, 'Not prepared: '); } };
  box.replaceChildren(el('section', {class: 'card'}, el('h3', {}, 'A creative experiment'), el('p', {class: 'muted'}, 'Codex can make images to explore designs, styles and concept art. The results come back to you; nothing becomes page artwork or a reference unless you take it.'),
    el('div', {class: 'row'}, purpose, subject), el('div', {class: 'ed-gap'}), brief, el('div', {class: 'row'}, go, el('button', {class: 'ghost', onclick: () => masters()}, 'Cancel')), msg));
}

project().then(p => { if (fromLink()) return; show('overview', true); if (p.pages.length) page(p.pages[0].id).catch(() => {}); }).catch(e => { $('#page-detail').textContent = 'Cannot load project: ' + e.message; });

// ---- versioned story sources ------------------------------------------------------------------------------
function storyBody(m, src) {
  return [el('h3', {}, 'Characters'), el('table', {}, ...m.characters.map(c => el('tr', {}, el('td', {class: 'mono'}, c.id), el('td', {}, c.name), el('td', {}, c.role || ''), el('td', {}, c.description || el('span', {class: 'muted'}, 'missing (optional)'))))),
    el('h3', {}, 'Scenes'), ...m.scenes.slice().sort((a, b) => a.order - b.order).map(sc => el('details', {class: 'card', 'data-scene': sc.id}, el('summary', {}, `${sc.order}. ${sc.title} (${sc.id})`),
      sc.content ? el('button', {onclick: async ev => { const r = await fetch(`/api/story/file?source=${encodeURIComponent(src)}&path=${encodeURIComponent(sc.content)}`); ev.target.replaceWith(el('pre', {}, await r.text())); }}, 'Show scene text') : el('div', {class: 'muted'}, 'scene text: missing (optional)'),
      el('table', {}, ...(sc.dialogue || []).map(d => el('tr', {}, el('td', {class: 'mono'}, d.id), el('td', {}, el('b', {}, d.speaker)), el('td', {}, d.text)))))),
    m.page_plan ? el('div', {}, el('h3', {}, 'Page plan'), el('table', {}, ...m.page_plan.map(p => el('tr', {}, el('td', {class: 'mono'}, p.page), el('td', {}, p.title || ''), el('td', {class: 'mono'}, (p.scenes || []).join(', ')), el('td', {class: 'mono'}, (p.dialogue || []).join(', ')))))) : el('p', {class: 'muted'}, 'page plan: missing (optional)')];
}
function diffView(d) {
  if (d.first_appointment) return el('div', {class: 'card'}, el('b', {}, 'First story source for this project. '), `${d.characters_added.length} characters, ${d.scenes_added.length} scenes, ${d.dialogue_added.length} dialogue lines.`);
  const row = (label, v) => el('tr', {}, el('td', {}, label), el('td', {class: 'mono'}, Array.isArray(v) ? (v.join(', ') || '—') : String(v)));
  return el('div', {class: 'card', id: 'story-diff'}, el('h4', {}, 'Before → after'), el('table', {}, row('title', d.title ? d.title.join(' → ') : 'unchanged'), row('premise changed', d.premise_changed),
      row('draft / handoff version', d.draft.join(' / ')), row('characters added', d.characters_added), row('characters removed', d.characters_removed), row('characters changed', d.characters_changed),
      row('scenes added', d.scenes_added), row('scenes removed', d.scenes_removed), row('scenes reordered', d.scenes_reordered), row('dialogue added', d.dialogue_added), row('dialogue removed', d.dialogue_removed)),
    ...Object.entries(d.dialogue_changed).map(([k, v]) => el('div', {class: 'mono', 'data-dialogue-changed': k}, `${k}: ${v.before.speaker}: “${v.before.text}” → ${v.after.speaker}: “${v.after.text}”`)),
    ...Object.entries(d.scenes_retitled || {}).map(([k, v]) => el('div', {class: 'mono'}, `scene ${k} title: “${v[0]}” → “${v[1]}”`)),
    (d.dialogue_moved || []).length ? el('div', {class: 'mono'}, 'dialogue moved to another scene: ' + d.dialogue_moved.join(', ')) : '',
    (d.fields_changed || []).length ? el('div', {class: 'mono'}, 'other fields changed: ' + d.fields_changed.join(', ')) : '',
    d.page_plan ? el('details', {}, el('summary', {}, 'page plan changed'), el('pre', {}, JSON.stringify(d.page_plan, null, 1))) : '',
    ...Object.entries(d.files_changed || {}).map(([k, lines]) => el('details', {}, el('summary', {}, `file ${k} changed`), el('pre', {}, lines.join('\n')))),
    ...Object.entries(d.scene_text).map(([k, lines]) => el('details', {}, el('summary', {}, `scene text ${k} changed`), el('pre', {}, lines.join('\n')))));
}
function storyVersions(s) {
  const v = s.versioned, cur = v.current, box = $('#view-story'); const msg = el('p', {id: 'story-msg', class: 'muted'});
  box.replaceChildren(el('h2', {}, cur ? cur.manifest.project_title : 'No story source appointed yet'),
    cur ? el('div', {class: 'card mono', id: 'story-current'}, `HUMAN-CONFIRMED STORY SOURCE ${cur.version_id} · draft ${cur.manifest.draft_id} v${cur.manifest.handoff_version} · confirmed ${cur.confirmation.confirmed_at} in a local browser session (not proof of identity)`) :
      el('p', {class: 'muted'}, 'Import a story handoff package (see STORY-HANDOFF.md), then confirm it here.'), msg);
  const pending = v.proposals.filter(p => p.state === 'PROPOSED_NOT_APPOINTED');
  if (pending.length) box.append(el('h3', {}, `Handoff proposals waiting for your decision (${pending.length})`));
  for (const p of v.proposals.filter(p => p.state === 'NOT_APPOINTABLE')) box.append(el('div', {class: 'card muted', 'data-proposal': p.proposal_id}, `${p.manifest.project_title} · ${p.proposal_id} · draft ${p.manifest.draft_id} v${p.manifest.handoff_version}: cannot be appointed (${p.blocked}). It stays in the project as a record.`));
  for (const p of pending) {
    const ack = el('input', {type: 'checkbox', class: 'story-ack', onchange: () => { btn.disabled = !ack.checked; }}); const phrase = {value: 'APPOINT THIS STORY SOURCE'};  // the window on your desktop is the confirmation; the words are sent for you
    const btn = el('button', {class: 'primary story-confirm', disabled: '', 'data-proposal': p.proposal_id, onclick: async () => {
      try { await human('/human/story', {operation: 'CONFIRM_STORY_PROPOSAL', proposal_id: p.proposal_id, base_version: cur ? cur.version_id : null, acknowledge_consequences: ack.checked, confirmation: phrase.value}); notice('This is now the story of your comic.', 'ok'); story(); }
      catch (e) { msg.className = 'bad'; msg.textContent = 'Not confirmed: ' + e.message + '. Open Story again to see which story source is appointed.'; } }}, 'Appoint it as the story');
    const changed = p.consequences.filter(c => !STORY_FINE.includes(c.currentness_after));
    box.append(el('section', {class: 'card', 'data-proposal': p.proposal_id}, el('h4', {}, `${p.manifest.project_title} · ${p.proposal_id}`),
      el('div', {class: 'mono muted small'}, `draft ${p.manifest.draft_id} v${p.manifest.handoff_version} · ${p.meta.imported_by === 'HUMAN' ? 'written by you in the Studio' : 'imported'} ${p.meta.imported_at}${p.meta.imported_by === 'HUMAN' ? '' : ' by ' + p.meta.imported_by}`),
      p.meta.imported_by === 'HUMAN' ? '' : el('div', {class: 'muted'}, `The package says: ${p.meta.declared_human_confirmation.status}${p.meta.declared_human_confirmation.note ? ' — ' + p.meta.declared_human_confirmation.note : ''}. That is the package's own claim, not a confirmation.`),
      p.meta.missing_optional.length ? el('div', {class: 'muted'}, 'Missing (left empty, never invented): ' + p.meta.missing_optional.join('; ')) : '',
      diffView(p.diff),
      el('h4', {}, 'Consequences'), changed.length ? el('div', {}, ...changed.map(c => el('div', {class: 'bad'}, `${c.page}: would become ${c.currentness_after}. Its lettering and any SELECTED / FINAL decision are kept unchanged; the page shows that its story source changed.`)))
        : el('div', {class: 'muted'}, 'No existing page is affected.'),
      el('details', {}, el('summary', {}, 'Read the proposed story'), ...storyBody(p.manifest, p.proposal_id)),
      p.meta.imported_by === 'HUMAN' ? el('button', {class: 'ghost story-continue', onclick: () => storyEditor(cur, {id: p.proposal_id, manifest: p.manifest}).catch(e => notice('This version cannot be opened for editing now. ' + e.message, 'bad'))}, 'Edit this version') : '',
      el('label', {}, ack, ' I have read the differences and the consequences'), el('div', {class: 'row'}, btn, el('span', {class: 'muted small'}, 'Windows asks you once more.'))));
  }
  if (cur) box.append(el('h3', {}, 'Appointed story'), ...storyBody(cur.manifest, cur.version_id));
  box.append(el('h3', {}, `Version history (${v.versions.length})`), el('table', {id: 'story-history'}, ...v.versions.slice().reverse().map(x => el('tr', {}, el('td', {class: 'mono'}, x.version_id), el('td', {}, x.title), el('td', {class: 'mono'}, x.draft.join(' v')),
    el('td', {}, x.confirmation.confirmed_at), el('td', {class: 'mono'}, `from ${x.confirmation.proposal_id}`), el('td', {}, cur && cur.version_id === x.version_id ? 'appointed' : 'earlier')))));
}

// ---- Codex work orders ------------------------------------------------------------------------------------
async function orders() {
  const d = await get('/api/work-orders'); const pj = await get('/api/project'); const box = $('#view-orders'); const msg = el('p', {id: 'wo-msg', class: 'muted'});
  const act = async body => { try { const r = await task('work-order-' + (body.id || 'new'), {PREPARE: 'Preparing a work order', REVIEW: 'Marking it reviewed', AUTHORIZE: 'Authorizing', ACCEPT: 'Accepting the result', REJECT: 'Rejecting'}[body.operation] || 'Work order', () => human('/human/work-order', body)); if (!r) return; msg.className = 'ok'; msg.textContent = 'Done.'; notice('Done: ' + ({PREPARE: 'prepared. It is not authorized yet.', REVIEW: 'marked as reviewed.', AUTHORIZE: 'authorized. Codex can now carry it out.', ACCEPT: 'accepted as a candidate.', REJECT: 'rejected.'}[body.operation] || 'recorded.'), 'ok'); orders(); } catch (e) { msg.className = 'bad'; msg.textContent = 'Not confirmed: ' + e.message + '. Open Work orders again to see its state.'; } };
  const langIn = el('input', {id: 'wo-language', size: 8, placeholder: pj.content_language || 'en', title: 'Language of the result, for example en or fr. Leave empty to use the language of this project.'});
  const opSel = el('select', {id: 'wo-op'}, ...['PAGE_LETTERING_REVIEW_NOTES', 'ARTWORK_CANDIDATE_FOR_PAGE', 'PANEL_REPAIR', 'PAGE_REWORK', 'ARTWORK_NORMALIZATION', 'PAGE_REGION_PROPOSAL', 'PANEL_BORDER', 'COMPOSITION_PROPOSAL', 'PAGE_ARTWORK_FROM_DIRECTION', 'CREATIVE_IMAGE', 'STORY_HANDOFF_IMPORT'].map(o => el('option', {value: o}, o)));
  const purposeSel = el('select', {id: 'wo-purpose', title: 'For CREATIVE_IMAGE: what the images are for.'}, ...['CONCEPT', 'STYLE', 'CHARACTER', 'IDENTITY_MASTER', 'LOCATION', 'PROP', 'OTHER'].map(o => el('option', {value: o}, o)));
  const subjectIn = el('input', {id: 'wo-subject', size: 14, placeholder: 'subject (library id)', title: 'For CREATIVE_IMAGE: the character, place or prop it is about (optional).'});
  const fromIn = el('input', {id: 'wo-from-images', size: 30, placeholder: 'earlier images (optional)', title: 'For CREATIVE_IMAGE: project images to work from, comma-separated, as the Creative Archive shows them (assets/creative/...).'});
  const panelsIn = el('input', {id: 'wo-panels', size: 10, placeholder: 'panels (borders)', title: 'For PANEL_BORDER: P1,P3; empty: every panel of the page.'}), styleIn = el('input', {id: 'wo-border-style', size: 14, placeholder: 'border style', title: 'For PANEL_BORDER: a style id of the border catalog (optional).'}), intensityIn = el('input', {id: 'wo-intensity', type: 'number', min: 1, max: 100, size: 4, placeholder: '%', title: 'An intensity of the style series.'}), fitIn = el('input', {id: 'wo-size-fit', type: 'checkbox', title: 'Allow returns of the same proportions; they are scaled to the crop size, nothing else.'});
  const bookIn = el('input', {id: 'wo-book-page', type: 'number', min: 1, size: 5, placeholder: 'next', title: 'For COMPOSITION_PROPOSAL and PAGE_ARTWORK_FROM_DIRECTION: the book page (empty: the next page).'});
  const prepBox = el('div', {id: 'wo-preparation'});
  const showPrep = async () => { try { const r = await get('/api/page-preparation?book_page=' + encodeURIComponent(bookIn.value.trim())); if (!bookIn.value.trim()) bookIn.value = r.book_page;
    const line = (cls, s) => el('li', {class: cls}, s);
    prepBox.replaceChildren(el('h3', {}, `Book page ${r.book_page} (${r.page}${r.page_in_project ? ', already in the project' : ''})`),
      el('p', {class: 'mono'}, `page map ${r.page_map ? r.page_map.document + ' ' + (r.page_map.label || '') + (r.page_map.row ? ' · ' + r.page_map.row.panels + ' panels' + (r.page_map.row.scene ? ' · scene ' + r.page_map.row.scene : '') : '') : '—'} · direction ${r.direction ? r.direction.document + ' ' + (r.direction.label || '') : '—'} · previous ${r.previous ? r.previous.page + ' ' + r.previous.approval : '—'} · composition ${r.composition ? 'approved in ' + r.composition.work_order + ' · ' + r.composition.panels.length + ' panels' : 'none approved'}`),
      el('ul', {}, ...r.blockers.map(x => line('bad', x)), ...r.warnings.map(x => line('muted', x)), ...(r.composition_notes || []).map(x => line('muted', x)), ...(r.direction_notes || []).map(x => line('muted', x)), ...(r.blockers.length ? [] : [line('ok', 'Nothing blocks an image work order for this page.')])),
      ...(r.text ? [el('details', {}, el('summary', {}, 'Read the page direction (as written)'), el('pre', {class: 'wo-direction-text', style: 'white-space:pre-wrap'}, r.text.page)),
        ...(r.text.scene ? [el('details', {}, el('summary', {}, 'Read the scene context of the page (as written)'), el('pre', {class: 'wo-direction-scene', style: 'white-space:pre-wrap'}, r.text.scene))] : []),
        el('details', {}, el('summary', {}, 'Read the common part of the pack (as written)'), el('pre', {class: 'wo-direction-common', style: 'white-space:pre-wrap'}, r.text.common || '(none)'))] : []));
  } catch (e) { prepBox.replaceChildren(el('p', {class: 'bad'}, 'Could not read the preparation: ' + e.message)); } };
  const castIn = el('input', {id: 'wo-cast', size: 24, placeholder: 'cast (references)', title: 'Characters whose reference images Codex gets, for example ANNA,BEN/Rain coat (a LOOK by its label). A repair names only the characters in the panel; empty: no reference images.'});
  const limitIn = el('input', {id: 'wo-reference-limit', type: 'number', min: 1, size: 4, placeholder: 'limit', title: 'How many images the image tool takes in one call. Over it, identity files of two characters share a reference sheet; nothing is dropped.'});
  const regionIn = el('input', {id: 'wo-region', size: 14, placeholder: 'region (repair)', title: 'For PANEL_REPAIR: x,y,w,h in artwork pixels or a panel id such as P3. Only this region is taken from the result.'});
  const sourceIn = el('input', {id: 'wo-repair-source', size: 30, placeholder: 'repair source (optional)', title: 'For PANEL_REPAIR with a region: an earlier artwork of the page to repair the region from (its project path, or an ART file of a run attempt, as Production shows it). The current artwork stays the target.'});
  const noteIn = el('input', {id: 'wo-note', size: 40, placeholder: 'What Codex is to do (needed for a repair or a rework)', title: 'For example: panel 3, the hand has six fingers; repair the hand only.'});
  const pageSel = el('select', {id: 'wo-page'}, el('option', {value: ''}, '(no page)'), ...pj.pages.map(p => el('option', {value: p.id}, p.id)));
  box.replaceChildren(el('h2', {}, 'AI work orders'), el('p', {class: 'muted'}, 'Your AI assistant executes authorized work orders from the command line. A prepared work order is not authorized. Only you can review, authorize, accept or reject work orders, and only here. Accepting a result never selects, finalizes or appoints anything.'), msg,
    el('div', {class: 'card row'}, 'Prepare: ', opSel, pageSel, el('button', {id: 'wo-prepare', onclick: () => act({operation: 'PREPARE', work_operation: opSel.value, page: pageSel.value || null, ...(['PAGE_ARTWORK_FROM_DIRECTION', 'COMPOSITION_PROPOSAL'].includes(opSel.value) ? {page: null, ...(bookIn.value.trim() ? {book_page: Number(bookIn.value.trim())} : {})} : {}), ...(opSel.value === 'CREATIVE_IMAGE' ? {page: null, purpose: purposeSel.value, ...(subjectIn.value.trim() ? {subject: subjectIn.value.trim()} : {}), ...(fromIn.value.trim() ? {from_images: fromIn.value.trim()} : {})} : {}), ...(noteIn.value.trim() ? {note: noteIn.value.trim()} : {}), ...(langIn.value.trim() ? {language: langIn.value.trim()} : {}), ...(castIn.value.trim() ? {cast: castIn.value.trim()} : {}), ...(limitIn.value.trim() ? {reference_limit: Number(limitIn.value.trim())} : {}), ...(regionIn.value.trim() ? {region: regionIn.value.trim()} : {}), ...(sourceIn.value.trim() ? {repair_source: sourceIn.value.trim()} : {}), ...(opSel.value === 'PANEL_BORDER' ? {...(panelsIn.value.trim() ? {panels: panelsIn.value.trim()} : {}), ...(styleIn.value.trim() ? {border_style: styleIn.value.trim()} : {}), ...(intensityIn.value.trim() ? {intensity: Number(intensityIn.value.trim())} : {}), ...(fitIn.checked ? {size_fit: true} : {})} : {})})}, 'Prepare work order'), ' ', noteIn, ' Result language: ', langIn),
    el('div', {class: 'card row'}, 'Image work orders: ', castIn, ' ', limitIn, ' ', regionIn, ' ', sourceIn),
    el('div', {class: 'card row'}, 'Creative images (no page: style experiments, designs, concept art; the note is the brief): ', purposeSel, ' ', subjectIn, ' ', fromIn),
    el('div', {class: 'card row'}, 'Panel borders: ', panelsIn, ' ', styleIn, ' ', intensityIn, ' ', el('label', {}, fitIn, ' size-only fit')),
    el('div', {class: 'card row'}, 'Book page for COMPOSITION_PROPOSAL and PAGE_ARTWORK_FROM_DIRECTION: ', bookIn, ' ', el('button', {id: 'wo-check-preparation', onclick: showPrep}, 'Check preparation'), prepBox),
    ...(d.unreadable || []).map(x => el('div', {class: 'card bad'}, `${x.id} cannot be read: ${x.problem}`)),
    ...d.work_orders.slice().reverse().map(w => { const o = w.order; const reason = el('input', {class: 'wo-reason', placeholder: 'reason (optional)', size: 24});
      const b = (label, operation, extra = {}) => el('button', {class: 'wo-' + operation.toLowerCase(), onclick: () => act({operation, id: o.id, order_sha256: o.order_sha256, ...extra})}, label);
      const actions = [];
      if (w.state === 'PREPARED') actions.push(b('Mark reviewed', 'REVIEW'));
      if (w.state === 'REVIEWED') actions.push(b('Authorize', 'AUTHORIZE', {confirmation: d.phrases.authorize}));
      if (w.state === 'VALIDATED') { actions.push(b('Accept as candidate', 'ACCEPT', {confirmation: d.phrases.accept})); if (['PANEL_REPAIR', 'PAGE_REWORK', 'ARTWORK_NORMALIZATION'].includes(w.order.operation)) actions.push(el('p', {class: 'muted'}, 'Accepting this result also lets Codex put the image on this page in a new working draft revision (lettering unchanged, undo returns the earlier artwork). It selects and approves nothing.')); if (w.order.operation === 'PANEL_BORDER') actions.push(el('p', {class: 'muted'}, 'Accepting keeps only the masked pixels of each panel whose return is usable; a failed panel is listed and not used. Codex then puts the borders on the page (borders.apply) as a new working draft revision that Undo takes back.')); if (w.order.operation === 'PAGE_REGION_PROPOSAL') actions.push(el('p', {class: 'muted'}, 'Accepting this result approves the proposed regions. Codex then puts them into the lettering of the page as a new working draft revision (regions.apply; undo takes it back). Findings against the regions are advice to you. It selects and approves no page.')); if (w.order.operation === 'PAGE_ARTWORK_FROM_DIRECTION') actions.push(el('p', {class: 'muted'}, `Accepting this result stores the image as an artwork candidate for the new page ${o.scope.new_page}. This is your acceptance of the working art; making the page from it is a separate step (page.add with this work order). It selects and approves nothing.`)); if (w.order.operation === 'COMPOSITION_PROPOSAL') actions.push(el('p', {class: 'muted'}, `Accepting this result approves this composition for book page ${o.scope.book_page}: an image work order for the page then draws to its panels. It approves no artwork.`)); }
      if (['PREPARED', 'REVIEWED', 'AUTHORIZED', 'RESULT_READY', 'VALIDATED'].includes(w.state)) actions.push(reason, b('Reject', 'REJECT', {get reason() { return reason.value; }}));
      const task = el('div', {class: 'codex-task'});
      const copy = el('button', {class: 'wo-copy', onclick: async () => { try { const t = await get('/api/work-order/codex-task?id=' + encodeURIComponent(o.id));
        if (!t.available) { task.replaceChildren(el('p', {class: 'bad'}, `No task to copy. ${t.explanation}`)); return; }
        t.text = t.text.replaceAll('--connection CONNECTION_CODE', '--connection ' + (await human('/human/connect', {})).code);
        const pre = el('textarea', {class: 'codex-task-text', readonly: '', rows: 14, style: 'width:100%'}); pre.value = t.text; let done = false; try { await navigator.clipboard.writeText(t.text); done = true; } catch (e) { done = false; }
        task.replaceChildren(el('p', {class: done ? 'ok' : 'muted'}, done ? 'Copied, with a connection to this comic. Paste it into a new Codex conversation. Copying decides nothing and authorizes nothing.' : 'Your browser did not allow copying. Select the text below and copy it.'), pre); if (!done) pre.select();
      } catch (e) { task.replaceChildren(el('p', {class: 'bad'}, 'Could not prepare the task: ' + e.message)); } }}, 'COPY WORK ORDER TASK');
      return el('section', {class: 'card', 'data-work-order': o.id}, el('h3', {}, `${o.id} · ${o.operation}`), el('div', {}, el('span', {class: 'state'}, w.state), ` page ${o.scope.page || (o.scope.book_page ? 'new ' + o.scope.new_page + ' (book page ' + o.scope.book_page + ')' : '—')} · prepared by ${o.prepared_by}`),
        ...(o.scope.region ? [el('div', {class: 'wo-region'}, `Repair region (only this is taken from the result): x,y,w,h = ${o.scope.region.join(',')}`)] : []),
        ...(o.scope.border_panels ? [el('div', {class: 'wo-border-panels'}, `Panels: ${Object.keys(o.scope.border_panels).join(', ')} · ${o.scope.calls} call(s)` + (o.scope.border_style ? ` · style ${o.scope.border_style.id} at ${o.scope.border_style.intensity}%` : ' · no style') + (o.scope.size_fit ? ' · size-only fit allowed' : '')),
          el('div', {class: 'row'}, ...Object.entries(o.scope.border_panels).map(([p, v]) => el('figure', {}, el('img', {class: 'art', alt: p + ' before', style: 'max-height:160px', src: `/api/work-order/input?id=${encodeURIComponent(o.id)}&path=${encodeURIComponent(v.crop.path)}`}), el('figcaption', {}, p + ' now'),
            ...(w.result && w.result.files[p + '.png'] ? [el('img', {class: 'art', alt: p + ' returned', style: 'max-height:160px', src: `/api/work-order/result?id=${encodeURIComponent(o.id)}&path=${encodeURIComponent(p + '.png')}`}), el('figcaption', {}, p + ' returned')] : []))))] : []),
        ...(o.scope.repair_source ? [el('div', {class: 'wo-repair-source'}, `Repair source (an earlier artwork; only the region is taken from it): ${o.scope.repair_source.path}`)] : []),
        ...(o.references ? [el('div', {class: 'wo-references'}, `References: cast ${o.references.cast.join(', ') || 'none'} · image tool limit ${o.references.limit || 'not given'} · ${o.references.images} images`),
          ...o.references.warnings.map(x => el('div', {class: 'bad'}, x))] : []),
        w.currentness.closed ? el('div', {class: 'muted'}, `${w.currentness.closed}: its preparation is no longer checked.`) : el('div', {class: w.currentness.current ? 'muted' : 'bad'}, w.currentness.current ? (o.scope.book_page ? 'The page map, direction, previous page and approved composition have not changed since this work order was prepared.' : o.scope.creative ? 'The style authority and the references have not changed since this work order was prepared.' : 'The story and page have not changed since this work order was prepared.') : (o.scope.book_page ? 'STALE: the page map, direction, previous page or approved composition has changed since this work order was prepared.' : o.scope.creative ? 'STALE: the style authority or a reference has changed since this work order was prepared.' : 'STALE: the story or page has changed since this work order was prepared.')),
        el('div', {class: 'mono'}, `story ${o.source.story_version || '—'} · page head ${short(o.source.page_head_hash)} · allowed output ${o.allowed_outputs.join(', ')}`),
        el('div', {}, o.deliverables.join(' ')), o.result_language ? el('div', {class: 'muted wo-lang'}, `Result language: ${o.result_language.language} (${{TASK: 'this task', PROJECT: 'this project', DEFAULT: 'default'}[o.result_language.from] || ''})`) : '', w.result ? el('div', {class: 'wo-result'}, 'Result (exactly the submitted files): ', ...Object.keys(w.result.files).map(f => /\.(png|jpe?g)$/i.test(f)
          ? el('span', {class: 'wo-pic'}, el('img', {class: 'art', alt: f, style: 'max-height:240px', src: `/api/work-order/result?id=${encodeURIComponent(o.id)}&path=${encodeURIComponent(f)}`}), el('a', {class: 'ghost-link small', href: `/api/work-order/result?id=${encodeURIComponent(o.id)}&path=${encodeURIComponent(f)}`, download: `${o.id} ${f}`}, 'Download'))
          : el('button', {onclick: async ev => { const r = await fetch(`/api/work-order/result?id=${encodeURIComponent(o.id)}&path=${encodeURIComponent(f)}`); ev.target.replaceWith(el('pre', {}, await r.text())); }}, 'Show ' + f))) : '',
        el('table', {}, ...w.events.map(e => el('tr', {}, el('td', {}, e.n), el('td', {}, e.state), el('td', {}, e.actor), el('td', {class: 'mono'}, e.at), el('td', {class: 'mono'}, (e.problems || []).join('; ') || (e.effect ? JSON.stringify(e.effect) : '')))) ),
        el('div', {class: 'row'}, copy, ...actions, ...(w.state === 'CHANGES_REQUESTED' ? [el('button', {class: 'primary wo-followup', onclick: () => act({operation: 'PREPARE_FOLLOWUP', id: o.id})}, 'Prepare linked follow-up order')] : [])), task); }));
}

// ---- Arrange the book: move pages, look at what changes, then decide it yourself (one window). Pages keep their ids. ----
function arrangeBook(nb, done) {
  const order = Object.entries(nb.numbers).sort((a, b) => a[1] - b[1]).map(([p]) => p), slots = order.map(p => nb.numbers[p]), msg = el('div', {role: 'status'});
  const list = el('ol', {class: 'arrange', id: 'arrange-list'}), reason = el('input', {id: 'arrange-reason', size: 40, maxlength: 300, placeholder: 'why (kept with the numbering)', 'aria-label': 'Why the pages move'});
  const go = el('button', {class: 'primary', id: 'arrange-apply', disabled: ''}, 'Renumber the book');
  const moved = () => order.filter((p, k) => nb.numbers[p] !== slots[k]);
  const draw = (focus) => { list.replaceChildren(...order.map((p, k) => el('li', {'data-page': p, class: nb.numbers[p] !== slots[k] ? 'moved' : ''}, el('span', {class: 'num'}, slots[k]), el('span', {class: 'grow'}, titles[p] ? `${titles[p]} ` : '', el('span', {class: 'mono muted'}, p), nb.numbers[p] !== slots[k] ? el('span', {class: 'muted'}, ` (now ${nb.numbers[p]})`) : ''),
    el('button', {class: 'ghost icon', 'aria-label': `Move ${p} earlier`, disabled: k ? null : '', onclick: () => { [order[k - 1], order[k]] = [order[k], order[k - 1]]; viewDirty = viewTyped = true; draw(`${p}-up`); }, 'data-focus': `${p}-up`}, '↑'),
    el('button', {class: 'ghost icon', 'aria-label': `Move ${p} later`, disabled: k < order.length - 1 ? null : '', onclick: () => { [order[k + 1], order[k]] = [order[k], order[k + 1]]; viewDirty = viewTyped = true; draw(`${p}-down`); }, 'data-focus': `${p}-down`}, '↓'))));
    go.disabled = !moved().length; if (focus) { const b = list.querySelector(`[data-focus="${focus}"]`); if (b && !b.disabled) b.focus(); } };
  go.onclick = async () => { msg.className = 'muted'; msg.textContent = '';
    try { const p = await task('renumber', 'Renumbering the book', async () => { const p = await post('/human/numbering-proposal', {numbers: order.map((pg, k) => `${pg}=${slots[k]}`).join(','), reason: reason.value.trim() || 'Arranged in the Studio'});
        await human('/human/decide', {kind: 'PAGE_NUMBERING', arguments: {proposal: p.proposal}}); return p; }, {button: go, stage: 'Waiting for your answer in the decision window'}); if (!p) return;
      viewDirty = viewTyped = false; notice(`The book is renumbered: ${p.changes.length} page(s) moved.`, 'ok'); done(); }
    catch (e) { tell(msg, e, 'Not renumbered: '); } };
  draw();
  return el('div', {class: 'card', id: 'arrange-book'}, el('h3', {}, 'Arrange the book'), el('p', {class: 'muted'}, 'Move pages earlier or later. Nothing moves until you renumber; Windows asks you once. Pages keep their ids, and every earlier numbering stays in the record.'),
    order.length ? list : el('p', {class: 'muted'}, 'There are no book pages yet.'), el('div', {class: 'row'}, reason, go), msg);
}

// ---- Production: the state of every book page, the batch preflight, the book numbering and the runs (read only, except preparing work orders) ----
const STAGE_WORDS = {PLANNED: 'Planned', IN_WORK: 'In work', COMPOSITION_APPROVED: 'Composition approved', ART_ACCEPTED: 'Working art accepted', LETTERING: 'Lettering', SELECTED: 'Approved', FINAL: 'Final', UNREADABLE: 'Cannot be read'};
async function production() {
  const box = $('#view-production'), msg = el('p', {id: 'pr-msg', class: 'muted'}), runsBox = el('div', {id: 'pr-runs'}), pfBox = el('div', {id: 'pr-preflight'});
  let s, nb; try { [s, nb] = await Promise.all([get('/api/production/state'), get('/api/numbering')]); } catch (e) { box.replaceChildren(el('h2', {}, 'Production'), el('p', {class: 'bad'}, 'The production state cannot be read: ' + e.message)); return; }
  const opSel = el('select', {id: 'pr-op'}, ...['COMPOSITION_PROPOSAL', 'PAGE_ARTWORK_FROM_DIRECTION', 'PAGE_REGION_PROPOSAL', 'PANEL_BORDER', 'PAGE_LETTERING_REVIEW_NOTES', 'ARTWORK_NORMALIZATION', 'PAGE_REWORK', 'PANEL_REPAIR', 'ARTWORK_CANDIDATE_FOR_PAGE'].map(o => el('option', {value: o}, o)));
  const pagesIn = el('input', {id: 'pr-pages', size: 16, placeholder: 'pages, e.g. 4-8', title: 'Book numbers such as 4-8 or 4,6; for work on existing pages also page ids. Empty: the next book page.'});
  const castIn = el('input', {id: 'pr-cast', size: 20, placeholder: 'cast (references)'}), limitIn = el('input', {id: 'pr-limit', type: 'number', min: 1, size: 4, placeholder: 'limit'}), noteIn = el('input', {id: 'pr-note', size: 30, placeholder: 'note (needed for a repair or a rework)'});
  const args = () => ({work_operation: opSel.value, ...(pagesIn.value.trim() ? {pages: pagesIn.value.trim()} : {}), ...(castIn.value.trim() ? {cast: castIn.value.trim()} : {}), ...(limitIn.value.trim() ? {reference_limit: Number(limitIn.value.trim())} : {}), ...(noteIn.value.trim() ? {note: noteIn.value.trim()} : {})});
  const check = async () => { const a = args(), qs = new URLSearchParams({operation: a.work_operation, ...(a.pages ? {pages: a.pages} : {}), ...(a.cast ? {cast: a.cast} : {}), ...(a.reference_limit ? {reference_limit: a.reference_limit} : {}), ...(a.note ? {note: a.note} : {})});
    try { const r = await get('/api/production/preflight?' + qs); pfBox.replaceChildren(el('p', {class: r.ready.length ? 'ok' : 'bad'}, `${r.ready.length} of ${r.pages.length} pages are ready for ${r.operation}.`),
      ...r.pages.map(x => el('div', {class: 'card pr-page', 'data-target': String(x.target)}, el('b', {}, x.book_page ? `Book page ${x.book_page}` : String(x.target)), ` ${x.page || ''} `, el('span', {class: 'state'}, x.ready ? 'READY' : 'BLOCKED'), x.closure_sha256 ? el('span', {class: 'mono muted'}, ' closure ' + short(x.closure_sha256)) : '',
        el('ul', {}, ...x.blockers.map(t => el('li', {class: 'bad'}, t)), ...x.warnings.map(t => el('li', {class: 'muted'}, t))))),
      r.ready.length ? el('button', {id: 'pr-prepare', onclick: async () => { try { const b = await task('prepare-batch', 'Preparing work orders', () => human('/human/work-order', {operation: 'PREPARE_BATCH', ...a}), {stage: 'Checking every page and preparing its work order'}); if (!b) return; msg.className = 'ok';
        msg.textContent = `Prepared ${b.prepared.length} work order(s): ${b.prepared.map(x => x.id).join(', ') || 'none'}. They are not authorized: review and authorize each under Work orders.` + (b.not_prepared.length ? ` Not prepared: ${b.not_prepared.map(x => x.target).join(', ')}.` : ''); production(); } catch (e) { tell(msg, e, 'Nothing was prepared: '); } }}, 'Prepare work orders for the ready pages') : '');
    } catch (e) { pfBox.replaceChildren(el('p', {class: 'bad'}, 'The pages could not be checked: ' + e.message)); } };
  const showRuns = async pg => { try { const l = await get('/api/runs?page=' + encodeURIComponent(pg)); const cards = [];
      for (const r of l.runs) { if (r.problems && r.problems.length && !r.label) { cards.push(el('div', {class: 'card bad'}, `${r.run_id}: ${r.problems.join('; ')}`)); continue; }
        const d = await get(`/api/run?page=${encodeURIComponent(pg)}&run=${encodeURIComponent(r.run_id)}`);
        cards.push(el('section', {class: 'card', 'data-run': r.run_id}, el('h4', {}, `${d.run.label} · ${d.run.origin}${d.read_only ? ' (read-only history)' : ''}`), el('p', {class: 'muted'}, d.note), ...d.problems.map(t => el('div', {class: 'bad'}, t)),
          ...d.attempts.map(a => el('div', {class: 'pr-attempt'}, el('b', {}, `Attempt ${a.n}`), ` · ${a.actor} · ${a.created_utc}` + (a.work_order ? ` · ${a.work_order.id} ${a.work_order.operation} ${a.work_order.state}` : '') + (a.note ? ' · ' + a.note : ''),
            el('div', {class: 'row'}, ...a.files.map(f => f.role === 'ART' && /\.(png|jpe?g)$/i.test(f.file) && !d.problems.length ? el('figure', {}, el('img', {class: 'art', alt: f.file, style: 'max-height:200px', src: `/api/run/file?page=${encodeURIComponent(pg)}&run=${encodeURIComponent(r.run_id)}&attempt=${a.n}&file=${encodeURIComponent(f.file)}`}), el('figcaption', {class: 'mono'}, `sources/runs/${pg}/${r.run_id}/attempts/${String(a.n).padStart(4, '0')}/files/${f.file}`))
              : el('span', {class: 'mono muted'}, `${f.role} ${f.file} `)))))));
      }
      runsBox.replaceChildren(el('h3', {}, `Runs of ${pg}`), ...(cards.length ? cards : [el('p', {class: 'muted'}, 'No runs yet.')]));
    } catch (e) { runsBox.replaceChildren(el('p', {class: 'bad'}, 'The runs cannot be read: ' + e.message)); } };
  const idx = await get('/api/project/index').catch(() => null);
  box.replaceChildren(el('h2', {}, 'Production'), idx ? more('Sources of truth', el('pre', {id: 'pr-index', style: 'white-space:pre-wrap'}, [`story: ${idx.story ? idx.story.title + ' ' + idx.story.version_id : '—'}`, `page map: ${idx.page_map || '—'} · numbering: ${idx.numbering ? 'epoch ' + idx.numbering.epoch : 'from the page ids'}`,
      `style authority: ${idx.style_authority.document ? idx.style_authority.document + ' ' + idx.style_authority.label : idx.style_authority.none}`, `library: ${Object.entries(idx.library).map(([k, n]) => n + ' ' + k.toLowerCase()).join(', ') || '—'} · pages: ${idx.pages}`,
      ...Object.entries(idx.documents).map(([t, ds]) => `${t}: ` + ds.map(d => d.problem ? `${d.document} (cannot be read)` : `${d.document} ${d.current || '—'}${d.by === 'IMPORTED_LABEL' ? ' (imported label)' : ''}`).join(', '))].join('\n'))) : '', el('p', {class: 'muted'}, 'Every book page from the page map and the project, compiled from the records now. Nothing here decides anything: checking pages writes nothing, and prepared work orders still need your review and authorization.'), msg,
    el('p', {class: 'mono muted'}, `page map ${s.page_map || '— (' + (s.page_map_note || '') + ')'} · numbering ${s.numbering ? 'epoch ' + s.numbering.epoch : 'from the page ids'} · state ${short(s.state_sha256)}`),
    el('table', {id: 'pr-state'}, el('tr', {}, ...['Book page', 'Page', 'Stage', 'Approval', 'Work orders', 'Runs', ''].map(h => el('th', {}, h))),
      ...s.pages.map(e => el('tr', {'data-book-page': e.book_page}, el('td', {}, e.book_page), el('td', {class: 'mono'}, (e.page || '—') + (e.reserved ? ' (reserved)' : '')), el('td', {}, STAGE_WORDS[e.stage] || e.stage, e.problem ? el('div', {class: 'bad'}, e.problem) : ''),
        el('td', {}, e.approval ? words(e.approval) + (e.final === 'FINAL_APPOINTED' ? ', final' : '') : '—'), el('td', {class: 'mono'}, e.work_orders.map(o => `${o.id} ${o.operation} ${o.state}`).join('; ') || '—'), el('td', {}, e.in_project ? String(e.runs ?? 0) : '—'),
        el('td', {}, e.in_project && e.page ? el('button', {class: 'pr-runs', onclick: () => showRuns(e.page)}, 'Runs') : '')))),
    s.pages_without_book_number.length ? el('p', {class: 'muted'}, 'Pages without a book number: ' + s.pages_without_book_number.join(', ')) : '',
    el('div', {class: 'card'}, el('h3', {}, 'Check pages'), el('div', {class: 'row'}, opSel, ' ', pagesIn, ' ', castIn, ' ', limitIn, ' ', noteIn, ' ', el('button', {id: 'pr-check', onclick: check}, 'Check pages')),
      el('p', {class: 'muted'}, 'Checks every page you name for this kind of work order and says, per page, what blocks it. A ready page shows its closure: exactly what its work order will be bound to.'), pfBox),
    arrangeBook(nb, () => production()),
    more(`Book numbering (${nb.epochs.length} change${nb.epochs.length === 1 ? '' : 's'} confirmed)`, el('p', {class: 'muted'}, 'A page keeps its id. Only you confirm a new numbering, here or in the Inbox; each confirmed numbering is listed here with what it moved.'),
      ...nb.epochs.map(x => el('div', {class: 'card'}, el('b', {}, `Numbering ${x.n}`), ` · ${x.created_utc} · ${x.reason}`, el('div', {class: 'mono'}, x.changes.map(c => `${c.page} ${c.from ?? 'new'}→${c.to}`).join(', '))))),
    el('div', {class: 'card'}, el('h3', {}, 'Canon check'), el('p', {class: 'muted'}, 'The CANON documents with their CURRENT versions, candidates and superseded versions, the style authority, and who is on each page: speakers the library does not have or the page does not show, and cast without an approved reference. Advice: you decide.'),
      el('button', {id: 'pr-canon', onclick: async ev => { const box = ev.target.parentNode.querySelector('.pr-canon-out') || ev.target.parentNode.appendChild(el('div', {class: 'pr-canon-out'})); try { const [st, sw] = await Promise.all([get('/api/canon/status'), get('/api/canon/sweep')]);
        box.replaceChildren(el('p', {class: 'mono'}, 'Style authority: ' + (st.style_authority.document ? `${st.style_authority.document} ${st.style_authority.label}` : st.style_authority.none)),
          ...Object.entries(st.categories).map(([cat, docs]) => el('div', {}, el('b', {}, cat), el('ul', {}, ...docs.map(d => el('li', {}, d.problem ? `${d.document}: ${d.problem}` : `${d.title} (${d.document}) · CURRENT ${d.current ? d.current.label + (d.current.by === 'HUMAN_DECISION' ? '' : ' (imported label)') : '—'} · ${d.candidates.length} candidate(s) · ${d.superseded.length} superseded`))))),
          el('p', {class: sw.findings ? 'muted' : 'ok'}, `${sw.findings} note(s) on pages and scenes.`),
          ...Object.entries(sw.pages).map(([pg, x]) => x.problem ? el('div', {class: 'bad'}, `${pg}: ${x.problem}`) : x.findings.length ? el('div', {class: 'card'}, el('b', {}, pg), ` visible cast: ${x.visible_cast.join(', ') || 'none'}`, el('ul', {}, ...x.findings.map(f => el('li', {}, `${f.code}: ${f.speaker || f.entity}${f.why ? ' (' + f.why + ')' : ''}`)))) : ''),
          ...sw.scenes.map(s => el('div', {class: 'muted'}, `${s.scene} ${s.title}: ${s.code} ${s.speakers.join(', ')}`)));
      } catch (e) { box.replaceChildren(el('p', {class: 'bad'}, 'The canon could not be read: ' + e.message)); } }}, 'Check canon')),
    el('div', {class: 'card'}, el('h3', {}, 'Lettering consistency'), el('p', {class: 'muted'}, 'Balloons whose font, size, style, emphasis, body size or layout differs from what their page usually has, pages that differ from the book, and spacing in the text. A difference can be intended: you decide.'),
      el('button', {id: 'pr-consistency', onclick: async ev => { const box = ev.target.parentNode.querySelector('.pr-cons') || ev.target.parentNode.appendChild(el('div', {class: 'pr-cons'})); try { const r = await get('/api/lettering/consistency');
        box.replaceChildren(el('p', {class: r.differences || r.spacing_issues ? 'muted' : 'ok'}, `${r.differences} difference(s), ${r.spacing_issues} spacing note(s).`),
          ...Object.entries(r.pages).map(([pg, x]) => x.problem ? el('div', {class: 'bad'}, `${pg}: ${x.problem}`) : (x.differences.length || x.spacing.length) ? el('div', {class: 'card'}, el('b', {}, pg), el('ul', {}, ...x.differences.map(d => el('li', {}, `${d.balloon}: ${d.property} ${JSON.stringify(d.value)} (the page usually has ${JSON.stringify(d.page_usual)}${d.set_on && d.set_on !== 'default' ? '; set on the ' + d.set_on : ''})`)), ...x.spacing.map(t => el('li', {class: 'muted'}, `${t.balloon}: ${t.issue}`)))) : ''),
          ...r.across_pages.map(d => el('div', {class: 'muted'}, `${d.page}: ${d.property} usually ${JSON.stringify(d.page_usual)}; most pages have ${JSON.stringify(d.book_usual)}`)));
      } catch (e) { box.replaceChildren(el('p', {class: 'bad'}, 'The lettering could not be read: ' + e.message)); } }}, 'Check lettering consistency')),
    runsBox);
}

// ---- Story at a glance, working ideas, the reader, page history (WP02/WP07/WP08 P1; docs/CREATOR-TOOLS.md) ----
async function storyGlance() {
  const box = el('section', {id: 'story-glance', class: 'card'}, el('h3', {}, 'Story at a glance'));
  try { const d = await get('/api/story/dashboard'), msg = el('p', {class: 'muted'});
    const idea = el('input', {id: 'idea-text', size: 50, maxlength: 2000, placeholder: 'an idea to come back to (one line)'});
    box.append(el('p', {class: 'muted'}, d.story ? `${d.story.title} · story ${d.story.version_id}` : 'No story is appointed yet.'), ...(d.problems || []).map(x => el('p', {class: 'bad'}, x)),
      d.scenes.length ? el('table', {id: 'glance-scenes'}, el('tr', {}, ...['Scene', 'Title', 'Lines', 'Speakers', 'Book pages'].map(h => el('th', {}, h))), ...d.scenes.map(s => el('tr', {}, el('td', {class: 'mono'}, s.id), el('td', {}, s.title), el('td', {}, s.dialogue), el('td', {}, s.speakers.join(', ')), el('td', {}, s.book_pages.join(', ') || '—')))) : '',
      d.scripts.length ? el('p', {class: 'mono'}, 'Scripts: ' + d.scripts.map(x => x.problem ? `${x.document} (cannot be read)` : `${x.document} ${x.current || '—'}${x.by === 'IMPORTED_LABEL' ? ' (imported label)' : ''}`).join(' · ')) : '',
      el('table', {id: 'glance-book'}, el('tr', {}, ...['Book page', 'Scene', 'Script', 'Page', 'Draft', 'Stage', ''].map(h => el('th', {}, h))),
        ...d.book.map(b => el('tr', {}, el('td', {}, b.book_page), el('td', {class: 'mono'}, b.scene || '—'), el('td', {}, b.script_version || '—'), el('td', {class: 'mono'}, b.page || b.reserved || '—'), el('td', {}, b.draft_revision ?? '—'), el('td', {}, b.stage),
          el('td', {}, b.page ? el('button', {class: 'glance-continue', onclick: () => openEditor(b.page)}, 'Continue editing') : '')))),
      el('h4', {}, 'Working ideas'), el('p', {class: 'muted'}, 'A note to come back to: it is never appointed and directs nothing.'),
      el('ul', {id: 'idea-list'}, ...d.ideas.map(t => el('li', {}, t))), el('div', {class: 'row'}, idea, el('button', {id: 'idea-add', onclick: async () => { try { await human('/human/idea', {text: idea.value}); story(); } catch (e) { tell(msg, e, 'Not added: '); } }}, 'Add idea')), msg);
  } catch (e) { box.append(el('p', {class: 'bad'}, 'The story overview cannot be read: ' + e.message)); }
  return box;
}
async function reader() {
  const box = $('#view-reader'); let r; try { r = await get('/api/reader'); } catch (e) { box.replaceChildren(el('h2', {}, 'Reader'), el('p', {class: 'bad'}, e.message)); return; }
  if (!r.pages.length) { box.replaceChildren(el('h2', {}, 'Reader'), el('p', {}, 'No pages yet.')); return; }
  let k = Math.max(0, r.pages.findIndex(p => p.page === localStorage.getItem('sandwich-reader-page'))), full = localStorage.getItem('sandwich-reader-full') === '1';
  const img = el('img', {class: 'art', id: 'reader-image', alt: ''}), cap = el('p', {class: 'muted', id: 'reader-caption'});
  const go = n => { k = Math.min(r.pages.length - 1, Math.max(0, n)); const p = r.pages[k]; localStorage.setItem('sandwich-reader-page', p.page); img.src = p.image || ''; img.alt = p.title; img.style.cssText = full ? 'width:100%' : 'max-height:85vh;max-width:100%';
    cap.textContent = `${p.book_page ? 'Book page ' + p.book_page + ' · ' : ''}${p.title} (${p.page}) · ${p.problem || p.shows} · ${k + 1} of ${r.pages.length}`; };
  box.replaceChildren(el('h2', {}, 'Reader'), el('p', {class: 'muted'}, r.note), el('div', {class: 'row'}, el('button', {id: 'reader-prev', onclick: () => go(k - 1)}, '← Previous'), el('button', {id: 'reader-next', onclick: () => go(k + 1)}, 'Next →'),
    el('button', {id: 'reader-fit', onclick: () => { full = !full; localStorage.setItem('sandwich-reader-full', full ? '1' : '0'); go(k); }}, 'Fit / full width'), el('button', {onclick: () => window.open(img.src, '_blank')}, 'Open the picture'), el('button', {id: 'reader-export', class: 'primary', onclick: () => exportView({})}, 'Export…'), el('button', {id: 'reader-full', onclick: () => document.fullscreenElement ? document.exitFullscreen() : box.requestFullscreen().catch(() => notice('Full screen is not available in this browser window.'))}, 'Full screen')), cap, img,
    el('div', {class: 'reader-strip', role: 'group', 'aria-label': 'Pages of the book'}, ...r.pages.map((x, n) => el('button', {class: 'reader-thumb', 'aria-label': `Go to ${x.title}`, onclick: () => go(n)}, x.image ? el('img', {src: x.image, alt: '', loading: 'lazy'}) : el('span', {}, n + 1)))));
  box.onkeydown = null; document.onkeydown = ev => { if ($('#view-reader').hidden || ev.altKey || ev.ctrlKey || ev.metaKey || /^(INPUT|TEXTAREA|SELECT)$/.test(ev.target.tagName)) return; if (ev.key === 'ArrowRight') go(k + 1); if (ev.key === 'ArrowLeft') go(k - 1); }; go(k);
}
async function pageHistory(id, box) {
  const label = el('input', {class: 'checkpoint-label', size: 24, maxlength: 120, placeholder: 'checkpoint name'}), msg = el('p', {class: 'muted'});
  try { const t = await get('/api/page/timeline?page=' + encodeURIComponent(id));
    box.replaceChildren(el('h3', {}, 'History'), el('p', {class: 'muted'}, t.note), el('div', {class: 'row'}, label, el('button', {class: 'checkpoint-add', onclick: async () => { try { await human('/human/checkpoint', {page: id, label: label.value}); pageHistory(id, box); } catch (e) { tell(msg, e, 'Not recorded: '); } }}, 'Record checkpoint')), msg,
      el('table', {class: 'page-timeline'}, ...t.items.slice(0, 200).map(i => el('tr', {}, el('td', {}, i.kind), el('td', {class: 'mono'}, typeof i.at === 'number' ? new Date(i.at * 1000).toISOString().slice(0, 19) : (i.at || '')), el('td', {}, i.what),
        el('td', {}, i.image ? el('a', {href: i.image, target: '_blank'}, 'picture') : '')))));
  } catch (e) { box.replaceChildren(el('p', {class: 'bad'}, 'The history cannot be read: ' + e.message)); }
}

// ---- Lettering, inside the Studio: the complete lettering editor of the page, in this window (WP07) ----
// It is the same editor with every tool it has; the Studio only shows it here, with the pages beside it.
async function lettering(id) {
  if (viewNow !== 'lettering') show('lettering', true); const t = turn('lettering'), box = $('#view-lettering'); let p, e;
  try { [p, e] = await Promise.all([get('/api/project'), get('/api/editor')]); } catch (x) { const m = el('div'); tell(m, x); box.replaceChildren(m); return; }
  if (t !== turns.lettering) return; const pageId = id || e.page || e.restart_page || current || (p.pages[0] || {}).id, msg = el('p', {id: 'lettering-msg', class: 'muted', role: 'status'});
  if (!p.pages.length) { box.replaceChildren(el('div', {class: 'empty-state'}, el('h3', {}, 'No pages to letter yet'), el('p', {class: 'muted'}, 'Make a page from your artwork first; then its lines are placed here.'), el('button', {class: 'primary', onclick: () => newPage()}, 'New page'))); return; }
  const sel = el('select', {id: 'lettering-page', 'aria-label': 'Page to letter', onchange: () => lettering(sel.value)}, ...p.pages.map(x => el('option', {value: x.id, selected: x.id === pageId}, `${x.order}. ${x.title}`)));
  const ready = e.state === 'EDITOR_READY' && e.page === pageId && e.url;
  const old = $('#lettering-frame'), frame = ready ? (old && old.dataset.page === pageId && old.getAttribute('src') === e.url ? old : el('iframe', {id: 'lettering-frame', class: 'lettering-frame', src: e.url, 'data-page': pageId, title: `Lettering editor: ${titles[pageId] || pageId}`})) : null;
  const go = el('button', {class: 'primary', id: 'lettering-open', onclick: async () => { msg.className = 'muted'; msg.textContent = 'Starting the lettering editor…';
    try { const r = await task('editor', 'Starting the lettering editor', () => human(e.state === 'EDITOR_FAILED' && e.restart_page === pageId ? '/human/restart-lettering' : '/human/open-lettering', {page: pageId}), {button: go, stage: 'Opening the page'}); if (!r) return; editorUrl = r.url; await project().catch(() => {}); lettering(pageId); } catch (x) { tell(msg, x, 'The editor did not start: '); } }},
    e.page && e.page !== pageId ? `Letter this page instead of ${e.page}` : 'Letter this page');
  box.replaceChildren(el('div', {class: 'lettering-bar'}, el('div', {class: 'ov-label'}, 'Lettering'), sel, ready ? el('span', {class: 'st draft'}, 'Editor open · every edit is saved as you make it') : '', el('span', {class: 'grow'}),
      ready ? el('a', {href: e.url, target: 'sandwich-lettering', class: 'ghost-link', id: 'editor-link'}, 'Open in its own tab') : go,
      el('button', {class: 'ghost', onclick: () => { show('pages', true); page(pageId); }}, 'Back to the page'), ready ? el('button', {class: 'ghost', id: 'lettering-close', onclick: async () => { try { await task('editor', 'Closing the lettering editor', () => human('/human/close-lettering', {})); await project(); lettering(pageId); } catch (x) { tell(msg, x, 'The editor did not close: '); } }}, 'Close editor') : ''),
    msg, frame || el('div', {class: 'empty-state'}, el('h3', {}, titles[pageId] || pageId), el('p', {class: 'muted'}, e.state === 'EDITOR_FAILED' ? 'The lettering editor stopped. Your saved work is not affected.' : 'The complete lettering editor opens here, inside the Studio. When you are done, press “Save checkpoint + preview” in it, then review the page.'), go));
}

// ---- Ask Codex, from where you are: a message with exactly what you are looking at. Copying it decides nothing. ----
function askCodex(context, label) {
  const dlg = el('div', {class: 'ask', role: 'dialog', 'aria-modal': 'true', 'aria-label': 'Ask AI Assistant'}), area = el('textarea', {rows: 5, 'aria-label': 'What should the assistant do?', placeholder: 'In your own words: what should your assistant do? For example: draw a second version of panel 3 with the fox closer.'}), out = el('p', {role: 'status'});
  const back = document.activeElement, close = () => { dlg.remove(); document.removeEventListener('keydown', esc); if (back && back.focus) back.focus(); };
  const esc = ev => { if (ev.key === 'Escape') close(); if (ev.key === 'Tab') { const f = [...dlg.querySelectorAll('button,textarea,input,a[href]')].filter(x => !x.disabled); if (!f.length) return; const first = f[0], last = f[f.length - 1]; if (ev.shiftKey && document.activeElement === first) { ev.preventDefault(); last.focus(); } else if (!ev.shiftKey && document.activeElement === last) { ev.preventDefault(); first.focus(); } } };
  const text = () => `${context}\n\nWhat I would like: ${area.value.trim()}\n\nPrepare what is needed and ask me in the Studio before anything is decided.`;
  const copy = el('button', {class: 'primary', onclick: () => { if (!area.value.trim()) { out.className = 'muted'; out.textContent = 'Write what the assistant should do first.'; return; } const pre = dlg.querySelector('.copy-text') || el('textarea', {class: 'copy-text', readonly: '', rows: 6, 'aria-label': 'Message for AI assistant'}); pre.value = text(); if (!pre.parentNode) dlg.querySelector('.ask-body').append(pre); clip(pre.value, pre, out, 'Copied. Paste it into your AI assistant conversation. Nothing has been decided.'); }}, 'Copy for AI Assistant');
  dlg.append(el('div', {class: 'ask-body card'}, el('h3', {}, 'Ask AI Assistant about ' + label), el('p', {class: 'muted small'}, 'Your assistant works on this comic only, and only what you authorize. Not connected yet? ', el('button', {class: 'ghost', onclick: () => { close(); connect(); }}, 'Connect AI Assistant')),
    el('pre', {class: 'mono small ask-context'}, context), area, el('div', {class: 'row'}, copy, el('button', {class: 'ghost', onclick: close}, 'Close')), out));
  document.body.append(dlg); document.addEventListener('keydown', esc); area.focus();
}

// ---- The open view follows the comic (WP08): when an assistant, another window or you changed something, the view is
// drawn again; never while you are typing in it or have unsaved changes there (then it says so, and you choose). ----
let changeToken = null, viewDirty = false;
document.addEventListener('input', ev => { if (ev.target.closest && ev.target.closest('main') && /^(INPUT|TEXTAREA|SELECT)$/.test(ev.target.tagName) && ev.target.type !== 'search' && !ev.target.closest('.toolbar,.strip-tools')) { viewDirty = true; if (ev.target.tagName === 'TEXTAREA' || (ev.target.tagName === 'INPUT' && !/^(checkbox|radio|range|file)$/.test(ev.target.type))) viewTyped = true; } }, true);
const REDRAW = {overview: () => overview(), decisions: () => inbox(), story: () => story(), documents: () => documentsView(), masters: () => masters(), history: () => historyView(), orders: () => orders(), production: () => production(), reader: () => reader(), pages: () => project(), ai: () => aiHub()};
async function followChanges() {
  let t; try { t = (await get('/api/changes')).token; } catch (e) { return; }
  if (changeToken === null || t === changeToken) { changeToken = t; return; }
  changeToken = t; const f = REDRAW[viewNow]; if (!f || RUNNING.size) return;
  const typing = document.activeElement && /^(INPUT|TEXTAREA|SELECT)$/.test(document.activeElement.tagName) && document.activeElement.closest('main');
  if (viewDirty || typing) { if (!$('#changed-note')) $('#main').prepend(el('div', {class: 'card warn', id: 'changed-note', role: 'status'}, 'Something in this comic changed in the meantime. ', el('button', {onclick: () => { viewDirty = false; $('#changed-note').remove(); f(); }}, 'Show the latest'), ' Your unsaved text here stays until you do.')); return; }
  const y = $('#main').scrollTop; await f(); $('#main').scrollTop = y;
}
const TAB_ID = Math.random().toString(16).slice(2) + Date.now().toString(16);
function sendTabStatus() {
  if (closed) return;
  post('/human/tab-status', {tab_id: TAB_ID, dirty: !!(viewDirty || viewTyped), view: viewNow || '', tasks: RUNNING.size}).catch(() => {});
}
setInterval(() => { if (!closed && document.visibilityState === 'visible') followChanges(); }, 4000);
setInterval(() => { if (!closed) sendTabStatus(); }, 4000);
document.addEventListener('input', () => { if (viewDirty || viewTyped) sendTabStatus(); }, true);


// ---- The AI workspace, live: whether Codex is connected, what it is working on, and asking it from here (WP08) ----
const ORDER_WORDS = {PREPARED: 'Prepared: look at it', REVIEWED: 'Reviewed: waiting for your authorization', AUTHORIZED: 'Authorized: Codex can carry it out', EXECUTING: 'Codex is working on it', RESULT_READY: 'Result submitted: being checked', VALIDATED: 'Result ready for you', ACCEPTED: 'Accepted', REJECTED: 'Rejected'};
async function aiHub() {
  const box = $('#ai-live'), t = turn('ai'); let c = null, w = null;
  try { [c, w] = await Promise.all([get('/api/connect').catch(() => null), get('/api/work-orders').catch(() => null)]); } catch (e) { /* each part says what it could not read */ }
  if (t !== turns.ai) return;
  const active = w ? w.work_orders.filter(x => !['ACCEPTED', 'REJECTED'].includes(x.state)) : [];
  box.replaceChildren(el('div', {class: 'hub'},
    el('div', {class: 'card'}, el('h3', {}, 'AI assistant now'), c ? el('p', {class: c.ready ? 'ok' : 'bad', id: 'ai-connection'}, c.ready ? (c.connections ? `Connected${c.last_used_utc ? ' · last used ' + new Date(c.last_used_utc * 1000).toTimeString().slice(0, 5) : ''}.` : 'Not connected yet. Connect it to let your AI assistant work on this comic.') : 'AI assistant cannot be connected now. ' + (c.problems || []).map(why).join(' ')) : el('p', {class: 'muted'}, 'The connection cannot be read now.'),
      el('div', {class: 'row'}, el('button', {class: 'primary', onclick: () => askCodex(`Comic: ${$('#project').textContent}`, 'this comic')}, 'Ask AI Assistant…'))),
    el('div', {class: 'card', id: 'ai-orders'}, el('h3', {}, `Work in progress (${active.length})`), active.length ? el('ul', {class: 'ov-list'}, ...active.slice(-8).reverse().map(x => el('li', {}, el('span', {class: 'grow'}, el('b', {}, x.order.id), ' ', OP_WORDS[x.order.operation] || x.order.operation, x.order.scope.page ? ` · ${pageName(x.order.scope.page)}` : ''), el('span', {class: 'st ' + (['VALIDATED', 'REVIEWED', 'PREPARED'].includes(x.state) ? 'draft' : 'approved')}, ORDER_WORDS[x.state] || x.state)))) : el('p', {class: 'muted'}, 'Nothing is being worked on.'),
      el('div', {class: 'row'}, el('button', {onclick: () => show('orders', true)}, 'Open work orders')))));
}


// ---- Export: the comic, or some of its pages, as PDF, CBZ, PNG or JPEG, from the pictures the Studio already rendered ----
// It changes nothing in the comic. A page without an image of what you asked for is listed and left out, never replaced.
let exportPreset = {}, exportChoice = {what: 'all', version: 'CURRENT', lettering: true, format: 'PDF', quality: 92, bleed: false, positions: ''};
const VERSION_WORDS = {CURRENT: 'The working version (the latest saved preview)', SELECTED: 'Approved pages (SELECTED)', FINAL: 'Final pages'};
const FORMAT_WORDS = {PDF: 'PDF', CBZ: 'CBZ (digital comic)', PNG: 'PNG images', JPEG: 'JPEG images'};
async function exportView(preset) {
  if (preset) exportPreset = preset;
  if (viewNow !== 'export') { show('export', true); return; }
  const t = turn('export'), box = $('#view-export'), c = exportChoice, msg = el('div', {role: 'status'}), list = el('div', {id: 'export-plan'}), result = el('div', {id: 'export-result', 'aria-live': 'polite'});
  if (exportPreset.pages) { c.what = 'chosen'; c.pages = exportPreset.pages; } exportPreset = {};
  const radio = (name, value, label, extra) => el('label', {class: 'export-opt'}, el('input', {type: 'radio', name, value, checked: c[name] === value ? '' : null, onchange: () => { c[name] = value; draw(); }}), ' ', label, extra || '');
  const range = el('input', {id: 'export-range', size: 14, placeholder: 'for example 1-4, 7', 'aria-label': 'Pages in reading order, for example 1-4, 7', value: c.positions, oninput: ev => { c.positions = ev.target.value; c.what = 'range'; const o = box.querySelector('input[name=what][value=range]'); if (o) o.checked = true; clearTimeout(range.t); range.t = setTimeout(draw, 400); }});
  const go = el('button', {class: 'primary', id: 'export-go'}, 'Export');
  const query = () => new URLSearchParams({version: c.version, lettering: c.lettering ? '1' : '0', ...(c.what === 'range' && c.positions.trim() ? {positions: c.positions.trim()} : {}), ...(c.what === 'chosen' && c.pages ? {pages: c.pages.join(',')} : {})});
  async function draw() {
    let p; try { p = await get('/api/export/plan?' + query()); } catch (e) { list.replaceChildren(); tell(msg, e); go.disabled = true; return; }
    if (t !== turns.export) return; msg.textContent = ''; msg.className = '';
    list.replaceChildren(el('p', {class: p.missing ? 'warn' : 'muted'}, `${p.ready} page${p.ready === 1 ? '' : 's'} ready${p.missing ? `, ${p.missing} left out (see below)` : ''}. ${p.note}`),
      el('table', {class: 'export-table'}, el('tr', {}, ...['#', 'Book page', 'Page', 'What is exported'].map(h => el('th', {}, h))), ...p.pages.map(r => el('tr', {'data-page': r.page || '', class: r.missing ? 'missing' : ''}, el('td', {}, r.position), el('td', {}, r.book_page ?? '—'), el('td', {}, r.title),
        el('td', {class: r.missing ? 'bad' : r.note ? 'warn' : 'ok'}, r.missing ? 'Left out: ' + r.missing : r.note ? r.note : 'Ready')))));
    go.disabled = !p.ready; go.textContent = p.ready ? `Export ${p.ready} page${p.ready === 1 ? '' : 's'} as ${FORMAT_WORDS[c.format]}` : 'Nothing to export';
  }
  go.onclick = async () => { result.replaceChildren();
    try { const r = await task('export', 'Exporting', () => post('/human/export', {format: c.format, version: c.version, lettering: c.lettering, bleed: c.bleed, quality: c.quality, ...(c.what === 'range' && c.positions.trim() ? {positions: c.positions.trim()} : {}), ...(c.what === 'chosen' && c.pages ? {pages: c.pages} : {})}), {button: go, stage: 'Making the files from the rendered pages'}); if (!r) return;
      const dl = `/export-file?folder=${encodeURIComponent(r.folder)}&name=${encodeURIComponent(r.download)}`;
      result.replaceChildren(el('div', {class: 'card ok'}, el('h3', {}, `Exported ${r.pages} page${r.pages === 1 ? '' : 's'}`), el('p', {}, 'Saved in ', el('b', {}, `${r.where}\\${r.folder}`), ' next to your comic. No page, decision or history changed.'),
        el('div', {class: 'row'}, el('a', {class: 'button primary', id: 'export-download', href: dl, download: r.download}, 'Download ' + r.download), el('button', {id: 'export-show', onclick: () => post('/human/show-export', {folder: r.folder, name: r.download}).catch(e => notice(e.message, 'bad'))}, 'Show in folder')),
        r.files.length > 1 ? more(`The ${r.files.length - 1} image file(s) in the folder`, el('ul', {}, ...r.files.slice(0, -1).map(f => el('li', {}, el('a', {href: `/export-file?folder=${encodeURIComponent(r.folder)}&name=${encodeURIComponent(f)}`, download: f}, f))))) : '',
        r.missing.length ? el('p', {class: 'warn'}, `${r.missing.length} page(s) were left out: ` + r.missing.map(x => `${x.position}. ${x.title}`).join(', ') + '.') : '',
        r.notes.length ? el('p', {class: 'muted'}, r.notes.map(x => `${x.position}. ${x.title}: ${x.note}`).join(' ')) : '', el('p', {class: 'muted small'}, r.print_note)));
      notice(`Exported ${r.pages} page(s) to ${r.where}\\${r.folder}.`, 'ok');
    } catch (e) { tell(result, e, 'Nothing was exported: '); } };
  const q = el('select', {id: 'export-quality', 'aria-label': 'Picture quality', onchange: ev => { c.quality = Number(ev.target.value); }}, ...[[100, 'Best (largest files)'], [92, 'High'], [85, 'Smaller files']].map(([v, tx]) => el('option', {value: v, selected: c.quality === v ? '' : null}, tx)));
  box.replaceChildren(el('div', {class: 'view-head'}, el('div', {}, el('div', {class: 'ov-label'}, 'Pages'), el('h2', {}, 'Export'), el('p', {class: 'lead'}, 'Your comic, or some of its pages, as files you can read, share or print elsewhere. They are made from the pages the Studio rendered, at 400 dpi. Nothing you made changes: no page, decision or history.'))),
    el('div', {class: 'export-form'},
      el('fieldset', {}, el('legend', {}, 'Which pages'), radio('what', 'all', 'The whole comic, in book order'), radio('what', 'range', 'Pages ', range), c.pages ? radio('what', 'chosen', `The ${c.pages.length} page(s) you chose`) : ''),
      el('fieldset', {}, el('legend', {}, 'Which version'), ...Object.entries(VERSION_WORDS).map(([v, tx]) => radio('version', v, tx)), el('label', {class: 'export-opt'}, el('input', {type: 'checkbox', id: 'export-lettering', checked: c.lettering ? '' : null, onchange: ev => { c.lettering = ev.target.checked; draw(); }}), ' With lettering')),
      el('fieldset', {}, el('legend', {}, 'As'), ...Object.entries(FORMAT_WORDS).map(([v, tx]) => radio('format', v, tx)), el('label', {class: 'export-opt'}, 'Quality (PDF and JPEG) ', q),
        el('label', {class: 'export-opt'}, el('input', {type: 'checkbox', id: 'export-bleed', checked: c.bleed ? '' : null, onchange: ev => { c.bleed = ev.target.checked; }}), ' Keep the bleed (the extra edge a printer trims)'))),
    el('div', {class: 'row'}, go, el('span', {class: 'muted small'}, 'PDF here is an ordinary digital PDF, not checked for print production.')), msg, result, list);
  draw();
}

// ---- Overview: where this comic stands and what to do next (read only; every part can fail on its own) ----
let overviewTurn = 0;
const STATE_CLASS = {FINAL: 'final', FINAL_APPOINTED: 'final', SELECTED: 'approved', HUMAN_REVIEW_APPROVED: 'approved', WORKING: 'draft', PAGE_NOT_READABLE: 'problem', DECISION_DATA_ERROR: 'problem'};
const isFinal = s => s === 'FINAL' || s === 'FINAL_APPOINTED', isApproved = s => s === 'SELECTED' || s === 'HUMAN_REVIEW_APPROVED';
function openPage(id) { show('pages', true); page(id).catch(e => { $('#page-detail').textContent = 'Cannot show this page: ' + e.message; }); }
async function overview() {
  const turn = ++overviewTurn, box = $('#view-overview');
  const soft = p => get(p).catch(e => ({failed: e}));
  const [p, ds, sd, rd, ed, ideas] = await Promise.all([soft('/api/project'), soft('/api/decisions'), soft('/api/story/dashboard'), soft('/api/reader'), soft('/api/editor'), soft('/api/ideas')]);
  if (turn !== overviewTurn) return;  // a newer look replaced this one
  if (p.failed) { box.replaceChildren(el('h2', {}, 'Overview'), el('p', {class: 'bad', role: 'alert'}, 'This comic cannot be read right now: ' + p.failed.message)); return; }
  const pages = p.pages || [], open = Array.isArray(ds) ? ds.filter(d => d.state === 'OPEN') : [], images = Object.fromEntries(((rd && rd.pages) || []).map(r => [r.page, r]));
  const story = sd && !sd.failed ? sd : null, ideaCount = ideas && !ideas.failed ? ideas.entries.length : null;
  const thumb = (id, title) => { const r = images[id]; return el('div', {class: 'ov-thumb'}, r && r.image ? el('img', {src: r.image, alt: `Page ${title}`, loading: 'lazy'}) : 'No picture yet'); };
  const stateOf = pg => el('span', {class: 'st ' + (STATE_CLASS[pg.review_state] || ''), 'data-state': pg.review_state}, pg.problem ? 'Cannot be read' : words(pg.review_state));
  const head = el('div', {class: 'ov-head'}, el('div', {}, el('div', {class: 'ov-label'}, 'Your comic'), el('h2', {id: 'overview-title'}, p.display_name),
      el('div', {class: 'muted', id: 'overview-summary'}, [pages.length === 1 ? '1 page' : `${pages.length} pages`, story && story.story ? `story ${story.story.title} · ${story.story.version_id}` : 'no story appointed yet', story ? `${story.scenes.length} scene${story.scenes.length === 1 ? '' : 's'}` : ''].filter(Boolean).join(' · '))),
    el('div', {class: 'actions row'}, pages.length ? el('button', {id: 'overview-read', onclick: () => show('reader', true)}, 'Read the comic') : ''));
  if (!pages.length) {
    const start = (id, title, text, view) => el('button', {class: 'ov-start', id, onclick: () => show(view, true)}, el('b', {}, title), el('span', {class: 'muted'}, text));
    box.replaceChildren(head, el('p', {class: 'lead'}, 'Nothing here yet. Start wherever you like: there is no required order.'),
      el('div', {class: 'ov-starts', id: 'overview-starts'}, start('ov-start-story', 'Story', 'Ideas, scenes and the story your pages follow.', 'story'), start('ov-start-visuals', 'Visuals', 'Characters, places and reference pictures.', 'masters'),
        start('ov-start-pages', 'Pages', 'The pages of the book, from artwork to lettering.', 'pages'), start('ov-start-ai', 'AI workspace', 'Optional help from Codex and a Layer 1 chat.', 'ai'), start('ov-start-guide', 'Guide', 'How the Studio works and this comic’s checklist.', 'start')),
      el('p', {class: 'muted'}, 'You can do all of it yourself here. Codex and a Layer 1 chat can help if you like; either way, you make every decision.'));
    return;
  }
  const editing = ed && !ed.failed && ed.page && pages.find(x => x.id === ed.page);
  const next = editing || pages.find(x => !x.problem && !isFinal(x.review_state) && !isApproved(x.review_state)) || pages[0];
  const waitingHere = open.find(d => d.request.kind === 'PAGE_SELECT' && d.request.facts.page === next.id);
  const fact = (id, n, label, view) => el('button', {class: 'ov-fact', id, onclick: () => show(view, true)}, el('b', {}, String(n)), el('span', {}, label));
  const cont = el('section', {class: 'card ov-continue', 'aria-labelledby': 'overview-next'},
    el('button', {class: 'ov-page', onclick: () => openPage(next.id), 'aria-label': `Open ${next.title}`}, thumb(next.id, next.title)),
    el('div', {}, el('div', {class: 'ov-label'}, editing ? 'Open in the lettering editor' : 'Continue'), el('h3', {id: 'overview-next', style: 'font-size:22px;margin:4px 0 8px'}, `${next.order}. ${next.title}`),
      el('p', {class: 'muted'}, stateOf(next), next.decisions && next.decisions.newer_working_version ? ' · a newer draft is waiting' : ''),
      el('div', {class: 'row'}, waitingHere ? el('button', {class: 'primary', id: 'overview-look', onclick: () => look(next.id)}, 'Look at it') : '',
        el('button', {class: waitingHere ? '' : 'primary', id: 'overview-open', onclick: () => openPage(next.id)}, 'Open the page'),
        el('button', {id: 'overview-letter', onclick: () => openEditor(next.id)}, editing ? 'Go to the lettering editor' : 'Open in lettering editor')),
      el('div', {class: 'ov-facts'}, fact('overview-final', pages.filter(x => isFinal(x.review_state)).length + ' / ' + pages.length, 'pages final', 'pages'),
        fact('overview-approved', pages.filter(x => isApproved(x.review_state)).length, 'approved, not final yet', 'pages'),
        fact('overview-waiting', open.length, open.length === 1 ? 'decision waiting for you' : 'decisions waiting for you', 'decisions'),
        ideaCount !== null ? fact('overview-ideas', ideaCount, ideaCount === 1 ? 'working idea' : 'working ideas', 'story') : '')));
  const book = el('section', {class: 'ov-section', 'aria-labelledby': 'overview-book'}, el('div', {class: 'ov-section-title'}, el('h3', {id: 'overview-book'}, 'The book'), el('span', {class: 'muted'}, `${pages.length} pages`), el('button', {class: 'ghost more-link', onclick: () => show('pages', true)}, 'All pages')),
    el('div', {class: 'ov-book', id: 'overview-pages'}, ...pages.map(pg => el('button', {class: 'ov-page', 'data-page': pg.id, onclick: () => openPage(pg.id), 'aria-label': `${pg.order}. ${pg.title}, ${pg.problem ? 'cannot be read' : words(pg.review_state)}`},
      thumb(pg.id, pg.title), el('span', {class: 'ov-name'}, `${pg.order}. ${pg.title}`), stateOf(pg)))));
  const needs = el('section', {'aria-labelledby': 'overview-needs'}, el('div', {class: 'ov-section-title'}, el('h3', {id: 'overview-needs'}, 'Needs you'), el('button', {class: 'ghost more-link', onclick: () => show('decisions', true)}, 'Open the Inbox')),
    Array.isArray(ds) ? (open.length ? el('ul', {class: 'ov-list', id: 'overview-decisions'}, ...open.slice(0, 6).map(d => el('li', {}, el('span', {class: 'grow'}, d.request.kind === 'PAGE_SELECT' ? `“${titles[d.request.facts.page] || d.request.facts.page}” is ready for your review` : `Do you want to ${d.request.question}?`),
      el('button', {onclick: () => d.request.kind === 'PAGE_SELECT' ? look(d.request.facts.page) : show('decisions', true)}, d.request.kind === 'PAGE_SELECT' ? 'Look at it' : 'Open'))), open.length > 6 ? el('li', {class: 'muted'}, `and ${open.length - 6} more in the Inbox`) : '')
      : el('p', {class: 'muted', id: 'overview-no-decisions'}, 'Nothing is waiting for you.')) : el('p', {class: 'bad'}, 'The decisions cannot be read right now: ' + ds.failed.message));
  const storyBox = el('section', {'aria-labelledby': 'overview-story'}, el('div', {class: 'ov-section-title'}, el('h3', {id: 'overview-story'}, 'Story'), el('button', {class: 'ghost more-link', onclick: () => show('story', true)}, 'Open Story')),
    story ? el('ul', {class: 'ov-list'}, el('li', {}, el('span', {class: 'grow'}, story.story ? `${story.story.title}` : 'No story is appointed yet.'), story.story ? el('span', {class: 'mono'}, story.story.version_id) : ''),
      el('li', {}, el('span', {class: 'grow'}, 'Scenes'), el('span', {}, String(story.scenes.length))), ideaCount !== null ? el('li', {}, el('span', {class: 'grow'}, 'Working ideas'), el('span', {}, String(ideaCount))) : '')
      : el('p', {class: 'bad'}, 'The story cannot be read right now: ' + sd.failed.message));
  box.replaceChildren(head, cont, book, el('div', {class: 'ov-grid ov-section'}, needs, storyBox));
}

// ---- Start: what the Studio is, how it works, where this project stands (read only; never blocks other views) ----
async function start() {
  const s = await get('/api/start'); const doc = (n, label) => el('a', {href: '/docs/' + n, target: '_blank', rel: 'noopener', 'data-doc': n}, label || n);
  $('#view-start').replaceChildren(
    el('h2', {}, s.product), el('p', {class: 'tagline'}, el('b', {}, s.tagline)), el('p', {class: 'muted'}, `Version ${s.version}. ${s.status}`),
    el('section', {class: 'card'}, el('h3', {}, 'What is Sandwich Studio?'),
      el('p', {}, 'A creative workspace for making comics with human-directed AI help. It keeps your story, characters, artwork, lettering, revisions and decisions together, with their history.')),
    el('section', {class: 'card', id: 'start-how'}, el('h3', {}, 'How does it work?'),
      el('table', {}, ...[['You (HUMAN / SHOULD)', 'develop and approve: you decide the story, authorize tasks, accept results and approve pages'],
        ['Layer 1 / COULD', 'proposes and plans: a separate chat assistant helps with premise, characters, scenes, dialogue and the story handoff'],
        ['Codex (Layer 2 / DID)', 'executes bounded operations: install, validate, import, build pages from your artwork, carry out authorized work orders'],
        ['Studio', 'organizes the project, and is where you review and decide']].map(([a, b]) => el('tr', {}, el('td', {}, el('b', {}, a)), el('td', {}, b)))),
      el('p', {class: 'muted'}, 'A passing check means that the files are well formed. It never means that they are approved. ', s.codex_status), el('p', {}, 'Read more: ', doc('HUMAN-SANDWICH.md', 'The Human Sandwich in Sandwich Studio'))),
    el('section', {class: 'card', id: 'start-checklist'}, el('h3', {}, 'How do I start? — this project'),
      el('ol', {}, ...s.steps.map(x => el('li', {class: x.done ? 'ok' : '', 'data-step': x.step}, (x.done ? '✓ ' : '○ ') + x.step,
        x.pending_proposals ? el('span', {class: 'muted'}, ` — ${x.pending_proposals} proposal(s) waiting in Story`) : '', ' · ', doc(x.help, 'how'),
        !x.done && x.next ? el('div', {class: 'muted next-step'}, 'Next: ' + x.next) : ''))),
      el('p', {class: 'muted'}, 'Ask Codex in ordinary words, or use the command line. Codex can work while the Studio is open (AGENT-ACTIONS.md); the command line needs it closed. You make the decisions here.')),
    el('section', {class: 'card'}, el('h3', {}, 'Guides (work offline)'), el('div', {class: 'row'}, ...s.docs.map(n => doc(n)))),
    el('section', {class: 'card', id: 'start-about'}, el('h3', {}, 'About'), el('p', {id: 'creator-credit'}, `Created by ${s.creator}.`),
      el('p', {}, 'Sandwich Studio applies the Human Sandwich Model from ', el('b', {}, s.upstream.name), ', created by ', s.upstream.creator, ' (', el('a', {href: s.upstream.licence_url, target: '_blank', rel: 'noopener noreferrer'}, s.upstream.licence), '). ',
        el('a', {href: s.upstream.url, target: '_blank', rel: 'noopener noreferrer', id: 'upstream-link'}, s.upstream.url), ' (opens in your browser; needs internet).'),
      el('p', {class: 'muted'}, 'Sandwich Studio is an independent adaptation, not endorsed by AI Madpakken (', doc('ATTRIBUTION.md', 'attribution'), '). Software licence: Apache License 2.0 (', doc('LICENSE_POLICY.md', 'licence policy'), '). This beta is published as a public pre-release. Your comic stays yours: ', doc('PRIVACY.md', 'privacy and your content'), '.')));
}

// ---- Decisions an agent asked for: nothing is decided until you confirm it here ----------------------------
let lastOpen = null;
function badge(list) { const open = list.filter(d => d.state === 'OPEN'), n = open.length, c = $('#inbox-count'); if (lastOpen !== null && lastOpen !== n && viewNow === 'overview') overview(); lastOpen = n; c.textContent = n || ''; c.hidden = !n; $('#nav-decisions').setAttribute('aria-label', n ? `Inbox, ${n} waiting` : 'Inbox');
  const p = open.filter(d => d.request.kind === 'PAGE_SELECT').pop(), w = $('#waiting'); if (!p || looking) { w.hidden = true; return; } if (w.dataset.request !== p.request.id) { w.dataset.request = p.request.id; w.replaceChildren(`A page is ready for you to look at: ${titles[p.request.facts.page] || p.request.facts.page}. `, el('button', {id: 'waiting-look', class: 'primary', onclick: () => look(p.request.facts.page)}, 'Look at it')); } w.hidden = false; }
function linked() { const m = /^#decision=(DR-[0-9]{4}-[0-9A-F]{8})$/.exec(location.hash); return m && m[1]; }
function fromLink() { const m = /^#page=([A-Z0-9_]+)$/.exec(location.hash); if (m) { history.replaceState(null, '', location.pathname); show('pages'); page(m[1]).catch(e => { $('#page-detail').textContent = 'Cannot show this page: ' + e.message; project(); }); return true; } if (!linked()) return false; openLinked(); return true; }
// A link to a page approval opens the review itself; everything else opens the list of decisions.
async function openLinked() { const id = linked(); try { const d = (await get('/api/decisions')).find(x => x.request.id === id); if (d && d.state === 'OPEN' && d.request.kind === 'PAGE_SELECT') { history.replaceState(null, '', location.pathname); return look(d.request.facts.page); } } catch (e) { /* the list shows the problem */ } show('decisions'); }
addEventListener('hashchange', fromLink);
// ---- The Inbox (issue #50): what waits for you, grouped, searchable; answer one, or an exact selection with one confirmation ----
// Each request is still answered on its own: checked again at that moment and recorded with its own outcome. What depends on
// seeing a result first, or would change a whole chain, is answered on its own; the Studio says why.
const INBOX_GROUP = {PAGE_SELECT: 'pages', PAGE_WITHDRAW: 'pages', PAGE_FINAL: 'pages', LETTERING_UNLOCK: 'pages', DIALOGUE_REVISION: 'pages', STORY_APPOINT: 'story', DOCUMENT_APPOINT: 'story', PAGE_NUMBERING: 'story', REFERENCE_RULING: 'visuals', WORK_ORDER_AUTHORIZE: 'orders', WORK_ORDER_ACCEPT: 'orders', WORK_ORDER_REJECT: 'orders'};
const INBOX_FILTERS = [['all', 'All'], ['pages', 'Pages'], ['story', 'Story and library'], ['visuals', 'Visuals'], ['orders', 'Work orders']];
const RULING_VERB = {APPROVE: 'Approve', SELECT: 'Select', REJECT: 'Reject', STYLE_COMPATIBLE: 'Mark as fitting the style:', STYLE_INCOMPATIBLE: 'Mark as not fitting the style:'};
const OUTCOME_WORDS = {CONFIRMED: 'Confirmed', DECLINED: 'Declined', SKIPPED: 'Skipped: it changed after you looked, so nothing was decided for it', REFUSED: 'Refused by its own check: nothing was decided for it', UNKNOWN: 'Not certain whether it took effect: look at it before you decide again', RECORDED: 'Already recorded'};
const pageName = p => titles[p] ? `“${titles[p]}”` : p;
function askedWhat(r) {  // the question in ordinary words, and what happens if you say yes
  const f = r.facts;
  switch (r.kind) {
    case 'PAGE_SELECT': return [`Approve ${pageName(f.page)}?`, `This exact version (revision ${f.editor_revision}) becomes the approved page. It is not FINAL.`];
    case 'PAGE_WITHDRAW': return [`Withdraw the approval of ${pageName(f.page)}?`, 'All work and history are kept. The selected copy is marked as work in progress.'];
    case 'PAGE_FINAL': return [`Make ${pageName(f.page)} final?`, 'It copies the page you approved, unchanged. It does not say that the page is ready for print.'];
    case 'STORY_APPOINT': return [`Use “${f.title}” as the story of this comic?`, 'Pages show whether their story source changed. Their lettering and decisions are kept.'];
    case 'DOCUMENT_APPOINT': return [`Make ${f.label} the current version of “${f.title}”?`, f.base_current ? 'It replaces the current version. Earlier versions are kept.' : 'It becomes the first current version of this document.'];
    case 'PAGE_NUMBERING': return ['Renumber the book pages?', `${f.changes.length} page(s) get another book number. Pages keep their ids.`];
    case 'REFERENCE_RULING': return [`${RULING_VERB[f.ruling] || f.ruling} this reference of ${f.name}${f.role ? ' for ' + f.role.toLowerCase() : ''}?`, f.ruling === 'REJECT' ? 'A rejected file is never given to a work order. It stays in the library.' : 'Your ruling is recorded with this file and kept.'];
    case 'WORK_ORDER_AUTHORIZE': return [`Let Codex carry out work order ${f.id}?`, `${(OP_WORDS[f.operation] || f.operation)}${f.page ? ' on ' + pageName(f.page) : ''}. Its result comes back to you to accept or not.`];
    case 'WORK_ORDER_ACCEPT': return [`Accept the result of work order ${f.id}?`, 'It becomes a candidate. It selects, finalizes and appoints nothing.'];
    case 'WORK_ORDER_REJECT': return [`Reject work order ${f.id}?`, 'It is closed. Its history is kept.'];
    case 'LETTERING_UNLOCK': return [`Unlock the ${f.component} of a balloon on ${pageName(f.page)}?`, 'The balloon can be changed again. Close the lettering editor first.'];
    case 'DIALOGUE_REVISION': return [`Apply dialogue revision on ${pageName(f.page)}?`, 'Creates a new working draft revision with updated balloons. Appointed script, INITIAL_STATE, SELECTED and FINAL stay unchanged.'];
    default: return [`Do you want to ${r.question}?`, ''];
  }
}
let inboxTurn = 0, inboxFilter = 'all', inboxSearch = '';
async function inbox() {
  const turn = ++inboxTurn, box = $('#view-decisions'), want = linked(); let data;
  try { data = await get('/api/decisions/inbox'); } catch (e) { const m = el('div'); tell(m, e, 'The Inbox cannot be read now: '); box.replaceChildren(el('h2', {}, 'Inbox'), m); return; }
  const list = data.requests; badge(list); const open = list.filter(d => d.state === 'OPEN'), rest = list.filter(d => d.state !== 'OPEN').reverse(), picks = new Map(), cards = [];
  for (const d of open) { try { cards.push(await decisionCard(d, d.request.id === want, picks)); } catch (e) { cards.push(el('div', {class: 'card bad'}, `A request cannot be shown: ${e.message} (${d.request.id})`)); } }
  if (turn !== inboxTurn) return;  // a newer look replaced this one
  viewDirty = false; viewTyped = false;
  if (want) history.replaceState(null, '', location.pathname);
  const result = el('div', {id: 'inbox-result', role: 'status', 'aria-live': 'polite'}), count = el('span', {id: 'inbox-selected', class: 'muted'});
  const chosen = () => [...picks.values()].filter(p => p.box.checked && !p.box.disabled && !p.card.hidden);  // only what is on the screen
  const all = el('input', {type: 'checkbox', id: 'inbox-select-all', 'aria-label': 'Select every request that can be answered together'});
  const yes = el('button', {id: 'inbox-confirm', class: 'primary', disabled: ''}, 'Confirm selected'), no = el('button', {id: 'inbox-decline', disabled: ''}, 'Decline selected');
  const sync = () => { const c = chosen(), ready = [...picks.values()].filter(p => !p.box.disabled && !p.card.hidden); count.textContent = c.length ? `${c.length} selected` : ready.length ? `${ready.length} can be answered together` : '';
    yes.disabled = no.disabled = !c.length; yes.textContent = c.length ? `Confirm ${c.length} selected` : 'Confirm selected'; no.textContent = c.length ? `Decline ${c.length} selected` : 'Decline selected'; all.checked = !!ready.length && c.length === ready.length; all.disabled = !ready.length; };
  for (const p of picks.values()) { p.box.addEventListener('change', sync); p.ready = sync; }
  all.onchange = () => { for (const p of picks.values()) if (!p.box.disabled && !p.card.hidden) p.box.checked = all.checked; sync(); };
  const send = answer => async () => {
    const c = chosen(); if (!c.length) return; result.className = 'muted'; result.textContent = '';
    try {
      const out = await task('inbox-batch', answer === 'CONFIRM' ? `Confirming ${c.length} decision(s)` : `Declining ${c.length} request(s)`, () => human('/human/decisions', {answer, items: c.map(p => p.item())}), {button: answer === 'CONFIRM' ? yes : no, stage: 'Waiting for your answer in the decision window'});
      if (!out) return;
      await inbox(); batchResult($('#inbox-result'), out, list); await project().catch(() => {});
    } catch (e) { tell(result, e, e.decision === 'NOT_RECORDED' || /NOT_CONFIRMED|BATCH_|LOOK_AT/.test(e.technical || '') ? 'Nothing was decided: ' : '', ''); }
  };
  yes.onclick = send('CONFIRM'); no.onclick = send('DECLINE');
  const counts = Object.fromEntries(INBOX_FILTERS.map(([k]) => [k, open.filter(d => k === 'all' || INBOX_GROUP[d.request.kind] === k).length]));
  const search = el('input', {type: 'search', id: 'inbox-search', placeholder: 'Search the Inbox', 'aria-label': 'Search the Inbox', value: inboxSearch});
  const apply = () => { const q = search.value.trim().toLowerCase(); inboxSearch = search.value; for (const c of cards) { const k = c.dataset.group; c.hidden = !((inboxFilter === 'all' || k === inboxFilter) && (!q || c.textContent.toLowerCase().includes(q))); const p = picks.get(c.id); if (c.hidden && p) p.box.checked = false; } sync(); $('#inbox-none-shown').hidden = !open.length || cards.some(c => !c.hidden); };
  search.oninput = apply;
  const chips = el('div', {class: 'seg', role: 'group', 'aria-label': 'Show'}, ...INBOX_FILTERS.map(([k, label]) => el('button', {'data-filter': k, 'aria-pressed': k === inboxFilter ? 'true' : 'false', onclick: ev => { inboxFilter = k; chips.querySelectorAll('button').forEach(b => b.setAttribute('aria-pressed', b === ev.currentTarget ? 'true' : 'false')); apply(); }}, label, counts[k] ? el('span', {class: 'count'}, counts[k]) : '')));
  box.replaceChildren(el('div', {class: 'view-head'}, el('div', {}, el('h2', {}, 'Inbox'), el('p', {class: 'lead'}, 'What waits for your decision. Your assistant can ask; only you can answer, and nothing is decided until you confirm it.'))),
    open.length ? el('div', {class: 'toolbar'}, chips, search) : '',
    open.length ? el('div', {class: 'selectbar', id: 'inbox-selectbar'}, el('label', {}, all, ' Select all'), count, el('span', {class: 'grow'}), no, yes) : '',
    open.length ? el('p', {class: 'muted small'}, 'When you confirm a selection, Windows asks you once for all of it. Each one is checked again before it is recorded; one that changed since you looked is skipped.') : '',
    result, open.length ? '' : el('div', {class: 'empty-state', id: 'no-decisions'}, el('h3', {}, 'Nothing is waiting for you'), el('p', {class: 'muted'}, 'When your assistant asks you something, or you ask to appoint or rule on something, it appears here.')),
    el('p', {class: 'muted', id: 'inbox-none-shown', hidden: ''}, 'Nothing here matches what you chose to show.'), el('div', {class: 'inbox-list'}, ...cards));
  if (rest.length || data.batches.length) box.append(more(`Answered and earlier (${rest.length})`,
    rest.length ? el('table', {id: 'decisions-earlier'}, el('tr', {}, ...['Request', 'Question', 'State', ''].map(h => el('th', {}, h))), ...rest.map(d => el('tr', {}, el('td', {class: 'mono'}, d.request.id), el('td', {}, d.request.question, d.outcome && d.outcome.via ? el('span', {class: 'muted'}, d.outcome.via.batch ? ` · answered together (${d.outcome.via.batch})` : ' · decided directly') : '', d.outcome && d.outcome.superseded_by ? el('span', {class: 'muted'}, ` · superseded by ${d.outcome.superseded_by}`) : ''), el('td', {}, el('span', {class: 'state'}, d.state), d.stale_reason ? el('div', {class: 'muted'}, why(d.stale_reason)) : '', d.state === 'WITHDRAWN' && d.outcome && d.outcome.reason ? el('div', {class: 'muted'}, d.outcome.reason) : ''),
      el('td', {}, d.state === 'STALE' ? el('button', {'data-dismiss': d.request.id, onclick: async () => { try { await human('/human/decision', {id: d.request.id, request_sha256: d.request.request_sha256, answer: 'DECLINE'}); inbox(); } catch (e) { tell(result, e, 'Refused: '); } }}, 'Dismiss') : '')))) : '',
    data.batches.length ? el('div', {id: 'decision-batches'}, el('h3', {}, 'Answered together'), ...data.batches.slice().reverse().map(b => el('div', {class: 'card', 'data-batch': b.id}, b.problem ? el('span', {class: 'bad'}, `${b.id}: ${b.problem}`) : [el('b', {}, `${b.answer === 'CONFIRM' ? 'Confirmed' : 'Declined'} together: ${b.items.length}`), el('span', {class: 'muted'}, ` · ${new Date(b.at * 1000).toLocaleString()} · ${b.id}`),
      el('ul', {}, ...b.items.map((it, k) => el('li', {}, `${it.question} (${it.id}) — `, b.results && b.results[k] ? (OUTCOME_WORDS[b.results[k].outcome] || b.results[k].outcome) : 'no outcome was filed: look at the request')))]))) : ''));
  apply(); sync();
  const t = want && document.getElementById(want); if (t) t.scrollIntoView();
}
function batchResult(box, out, list) {
  const name = id => { const d = list.find(x => x.request.id === id); return d ? askedWhat(d.request)[0] : id; }, n = k => out.results.filter(x => x.outcome === k).length;
  const good = out.results.every(x => x.outcome === 'CONFIRMED' || x.outcome === 'DECLINED');
  box.className = good ? 'card ok' : 'card warn'; box.setAttribute('role', 'status');
  box.replaceChildren(el('b', {}, [n('CONFIRMED') && `${n('CONFIRMED')} confirmed`, n('DECLINED') && `${n('DECLINED')} declined`, n('SKIPPED') && `${n('SKIPPED')} skipped`, n('REFUSED') && `${n('REFUSED')} refused`, n('UNKNOWN') && `${n('UNKNOWN')} not certain`].filter(Boolean).join(' · ') + '.'),
    el('ul', {}, ...out.results.map(x => el('li', {'data-outcome': x.outcome}, `${name(x.id)} — ${OUTCOME_WORDS[x.outcome] || x.outcome}`, x.reason ? el('span', {class: 'muted'}, ' (' + why(x.reason) + ')') : ''))), el('p', {class: 'muted small'}, `Recorded as ${out.id}. Each answer is also kept with its own request.`));
  if (good) notice(box.firstChild.textContent, 'ok');
}
// A dialogue revision in the Studio's own words (dialogue_revisions.py): the preview, the Inbox and the window say the same.
const CHANGE_GROUPS = [['What changes', ['text', 'speaker', 'panel', 'order', 'added', 'removed', 'tail', 'joined'], ''], ['What is lost', ['lost'], 'warn'], ['Why it cannot be applied', ['error'], 'bad'], ['Already on the page', ['already'], 'muted']];
function dialogueChanges(r) {
  return [el('p', {class: 'dialogue-summary'}, el('b', {}, r.summary)), ...CHANGE_GROUPS.map(([name, kinds, cls]) => { const ls = r.lines.filter(l => kinds.includes(l.kind)); return ls.length ? el('div', {class: ('dialogue-group ' + cls).trim(), 'data-group': name}, el('div', {class: 'dcard-kind'}, name), el('ul', {}, ...ls.map(l => el('li', {'data-change': l.kind}, l.text)))) : ''; })];
}
function tailQuestions(choices, picks, changed) {
  return choices.map(c => { const s = el('select', {class: 'tail-choice', 'data-entry': c.entry_id, 'aria-label': c.question, onchange: () => { if (s.value) picks[c.entry_id] = s.value; else delete picks[c.entry_id]; changed(); }}, el('option', {value: ''}, 'Choose…'), ...c.options.map(o => el('option', {value: o.value}, o.label)));
    return el('div', {class: 'card'}, el('p', {}, c.question), el('p', {class: 'muted small'}, 'The Studio does not guess. The tail points at:'), s); });
}
async function decisionCard(d, focused, picks) {
  const r = d.request, f = r.facts, msg = el('div', {class: 'decision-result', role: 'status'}), extra = {}, kids = []; let media = null, shown = false;
  const [title, impact] = askedWhat(r), group = INBOX_GROUP[r.kind] || 'all';
  // What the HUMAN looked at is said by the HUMAN: a page approval or FINAL by its picture being shown (as in Review), anything else by
  // ticking that they looked at it, which is possible only once everything the card shows (also its pictures) is there.
  const byPicture = r.kind === 'PAGE_SELECT' || r.kind === 'PAGE_FINAL'; let pending = 0, broken = false, built = false, ready = () => true;
  const pick = picks && !d.on_its_own ? el('input', {type: 'checkbox', class: 'decision-pick', disabled: '', 'aria-label': 'Select: ' + title, 'aria-describedby': r.id + '-hint'}) : null;
  const looked = byPicture ? null : el('input', {type: 'checkbox', class: 'decision-looked', disabled: '', onchange: () => sync()});
  const hint = el('p', {class: 'muted small', id: r.id + '-hint'}, byPicture ? 'You can confirm or select it once its picture is shown.' : 'Tick that you have looked at it; then you can confirm it or select it.');
  const watch = img => { pending++; img.addEventListener('load', () => { if (img.naturalWidth > 1) { pending--; if (!pending && !broken) shown = true; sync(); } }); img.addEventListener('error', () => { broken = true; shown = false; msg.className = 'bad'; msg.textContent = 'A picture could not be shown, so this cannot be confirmed here now.'; sync(); }); return img; };
  const picture = (src, alt) => watch(el('img', {class: 'art decision-art', alt, src, loading: 'lazy'}));
  const field = (k, label) => { const i = el('input', {class: 'decision-' + k, 'aria-label': label, placeholder: label}); extra[k] = i; return i; };
  if (r.kind === 'PAGE_SELECT') { media = picture(`/page/${f.page}/version/${f.version_id}/REVIEW.png`, `${titles[f.page] || f.page}: the version to approve (opens the review)`); media.addEventListener('click', () => look(f.page)); }
  else if (r.kind === 'PAGE_WITHDRAW' || r.kind === 'PAGE_FINAL') { media = picture(`/page/${f.page}/version/${f.version_id}/REVIEW.png`, 'the selected page'); kids.push(more('Details', el('div', {class: 'mono'}, `Page ${f.page}, revision ${f.editor_revision} · version ${f.version_id}`)));
    if (r.kind === 'PAGE_FINAL') kids.push(more('Add references (optional)', el('p', {class: 'muted'}, 'They are recorded as you enter them; the product does not check them. What you leave empty is recorded as not given.'), el('div', {class: 'row'}, field('approver', 'Approver name'), field('layout_reference', 'Layout approval reference'), field('final_qa_reference', 'Final QA reference')))); }
  else if (r.kind === 'STORY_APPOINT') { const s = await get('/api/story'), p = s.versioned && s.versioned.proposals.find(x => x.proposal_id === f.proposal_id);
    kids.push(el('div', {class: 'mono'}, `${f.title} · draft ${f.draft.join(' v')} · ${f.proposal_id}`), ...(p ? [diffView(p.diff), el('details', {}, el('summary', {}, 'Read the proposed story'), ...storyBody(p.manifest, p.proposal_id))] : []), ...f.consequences.filter(c => c.currentness_after !== 'CURRENT').map(c => el('div', {class: 'bad'}, `${c.page}: would become ${c.currentness_after}. Lettering and decisions are kept.`))); shown = true; }
  else if (r.kind === 'DOCUMENT_APPOINT') { const dd = await get(`/api/document/diff?id=${encodeURIComponent(f.document)}&from=${f.base_current || f.version_id}&to=${f.version_id}`).catch(() => null);
    const tx = !f.base_current || f.confirms_imported_label ? await get(`/api/document/text?id=${encodeURIComponent(f.document)}&version=${f.version_id}`).catch(() => null) : null;
    const imp = await get(`/api/document/impact?id=${encodeURIComponent(f.document)}&version=${f.version_id}`).catch(() => null);
    if (imp) kids.push(el('div', {class: 'document-impact'}, ...(imp.book_pages_changed && imp.book_pages_changed.length ? [el('p', {class: 'bad'}, `Book pages whose preparation changes: ${imp.book_pages_changed.join(', ')}.`)] : []), ...(imp.open_work_orders_that_would_go_stale.length ? [el('p', {class: 'bad'}, `Open work orders that would go stale: ${imp.open_work_orders_that_would_go_stale.map(o => o.id).join(', ')}.`)] : [])));
    kids.push(el('div', {class: 'mono muted'}, `${f.title} (${f.type}) · version ${f.label} · ${f.version_id}`), f.confirms_imported_label ? el('p', {}, 'It confirms the imported label: this version becomes CURRENT by your decision.') : '',
      f.pages_that_would_change.length ? el('p', {class: 'bad'}, `Pages whose dialogue no longer matches this version: ${f.pages_that_would_change.join(', ')}. Their lettering is not changed.`) : '',
      more(f.base_current && !f.confirms_imported_label ? 'Changes from the current version' : 'Read this version', tx ? el('pre', {class: 'document-text'}, tx.text) : '', dd && dd.truncated ? el('p', {class: 'muted'}, 'The list of changes is shortened; read the whole version in the Library.') : '', dd && f.base_current && !f.confirms_imported_label ? el('pre', {class: 'document-diff'}, dd.diff.join('\n')) : ''),
      el('button', {class: 'ghost', onclick: () => documentsView(f.document).then(() => show('documents', true))}, 'Open it in the Library')); shown = true; }
  else if (r.kind === 'PAGE_NUMBERING') { kids.push(el('p', {}, f.insert_at ? `A new book page ${f.insert_at} is inserted; the pages from it on move one on. Pages keep their ids.` : 'Pages get other book numbers. Pages keep their ids.'), el('p', {class: 'muted'}, 'Reason: ' + f.reason),
    el('table', {class: 'numbering-changes'}, el('tr', {}, el('th', {}, 'Page'), el('th', {}, 'Now'), el('th', {}, 'Then')), ...f.changes.map(c => el('tr', {}, el('td', {class: 'mono'}, c.page + (c.page === f.reserved ? ' (reserved for the new page)' : '')), el('td', {}, c.from ?? '—'), el('td', {}, c.to)))),
    f.documents_for_earlier_numbering.length ? el('p', {class: 'bad'}, `Written for the earlier numbering: ${f.documents_for_earlier_numbering.join(', ')}. The pages that move are not prepared from them until you appoint versions for the new numbering.`) : '',
    f.numbered_documents.length ? el('p', {}, `Your assistant says these are already written for the new numbering: ${f.numbered_documents.join(', ')}. If you confirm, they are used for it as they are.`) : ''); shown = true; }
  else if (r.kind === 'REFERENCE_RULING') { media = picture('/asset?path=' + encodeURIComponent(f.path), f.name); kids.push(el('div', {class: 'muted'}, `${f.name} (${f.kind.toLowerCase()}) · ${f.role || 'no role'} · now ${f.status_now || '—'}`), f.note ? el('p', {class: 'muted'}, 'Reason: ' + f.note) : ''); }
  else if (r.kind === 'LETTERING_UNLOCK') { kids.push(el('div', {}, `Balloon ${f.balloon_id}: “${f.text}”.`)); shown = true; }
  else if (r.kind === 'DIALOGUE_REVISION') {
    if (!f.lines) kids.push(el('p', {class: 'bad'}, 'This request was made by an earlier version and does not say everything it changes. Decline it and ask for a new one.'));
    else {
      kids.push(el('div', {class: 'muted'}, `Proposal ${f.proposal_id} · ${f.diff.unchanged_count} line(s) unchanged`), ...dialogueChanges(f), f.note ? el('p', {class: 'muted'}, 'Note: ' + f.note) : '');
      if (f.choices.length) { const tails = {}; extra._tails = () => tails; ready = () => f.choices.every(c => tails[c.entry_id]); kids.push(...tailQuestions(f.choices, tails, () => sync())); hint.textContent = 'Choose where each tail points and tick that you have looked at it; then you can confirm it.'; }
      if (f.lines.some(l => l.kind === 'error')) ready = () => false;
    }
    shown = true;
  }
  else { const all = await get('/api/work-orders'), w = all.work_orders.find(x => x.order.id === f.id); kids.push(el('div', {class: 'mono muted'}, `${f.id} · ${f.operation} · page ${f.page || '—'} · ${f.state}`), ...(w ? [el('div', {}, w.order.deliverables.join(' ')), w.order.result_language ? el('div', {class: 'muted'}, 'Result language: ' + w.order.result_language.language) : '', w.order.note ? el('div', {}, 'Note: ' + w.order.note) : ''] : []));
    const imgs = Object.keys(f.result_files || {}).filter(n => /\.(png|jpe?g)$/i.test(n)), texts = Object.keys(f.result_files || {}).filter(n => !/\.(png|jpe?g)$/i.test(n)), src = n => `/api/work-order/result?id=${encodeURIComponent(f.id)}&path=${encodeURIComponent(n)}`;
    if (imgs.length) kids.push(el('div', {class: 'thumbs'}, ...imgs.map(n => watch(el('img', {class: 'art', alt: n, style: 'max-height:320px', src: src(n)})))));
    kids.push(...texts.map(n => el('button', {class: 'ghost', onclick: async ev => { const x = await fetch(src(n)); ev.target.replaceWith(el('pre', {}, await x.text())); }}, 'Show ' + n)));
    if (r.kind === 'WORK_ORDER_REJECT') kids.push(field('reason', 'reason (optional)'));
    if (r.kind === 'WORK_ORDER_ACCEPT') {
      const pField = field('preserve', 'What to preserve (optional)'), cField = field('change', 'What to change (optional)');
      if (w && w.revision_draft) { pField.value = w.revision_draft.preserve || ''; cField.value = w.revision_draft.change || ''; kids.push(el('p', {class: 'muted small'}, 'Draft revision notes from your assistant (not decided):')); }
      kids.push(el('div', {class: 'row'}, pField, cField));
      if (['PAGE_ARTWORK_FROM_DIRECTION', 'PAGE_REWORK', 'PANEL_REPAIR'].includes(f.operation)) {
        const panels = Array.isArray(f.available_panels) && f.available_panels.length ? f.available_panels : [];
        const scopeSel = el('select', {'aria-label': 'Revision scope'},
          el('option', {value: ''}, 'Revision scope (optional)'),
          ...(panels.length ? [el('option', {value: 'PANEL_REPAIR'}, 'Panel repair (selected panels only)')] : []),
          el('option', {value: 'PAGE_REWORK'}, 'Full-page rework'),
          el('option', {value: 'KEEP_DRAFT'}, 'Keep draft as-is (record notes)'));
        const panelChecks = panels.map(pid => { const cb = el('input', {type: 'checkbox', value: pid}); return {pid, cb, wrap: el('label', {class: 'check'}, cb, ' ' + pid)}; });
        const panelSummary = el('div', {class: 'muted small'});
        const panelBox = el('div', {class: 'row', hidden: ''}, ...panelChecks.map(x => x.wrap), panelSummary);
        const updatePanels = () => {
          panelBox.hidden = scopeSel.value !== 'PANEL_REPAIR';
          const picked = panelChecks.filter(x => x.cb.checked).map(x => x.pid);
          const kept = panels.filter(p => !picked.includes(p));
          panelSummary.textContent = picked.length ? `Unchanged panels: ${kept.length ? kept.join(', ') : 'none'}.` : 'Pick at least one panel to repair.';
        };
        scopeSel.onchange = updatePanels; panelChecks.forEach(x => { x.cb.onchange = updatePanels; });
        extra._revision_scope = () => scopeSel.value ? {kind: scopeSel.value, ...(scopeSel.value === 'PANEL_REPAIR' ? {panels: panelChecks.filter(x => x.cb.checked).map(x => x.pid)} : {})} : null;
        kids.push(el('div', {class: 'row'}, scopeSel), panelBox);
      }
    }
    if (!imgs.length) shown = true; }
  const yes = el('button', {class: 'primary decision-yes', disabled: ''}, r.kind === 'PAGE_SELECT' ? 'Approve' : r.kind === 'WORK_ORDER_ACCEPT' ? 'Accept result' : 'Confirm');
  const reqChanges = r.kind === 'WORK_ORDER_ACCEPT' ? el('button', {class: 'decision-changes', disabled: ''}, 'Request changes') : null;
  const no = el('button', {class: 'decision-no'}, 'Decline');
  const lookBtn = r.kind === 'PAGE_SELECT' ? el('button', {class: 'decision-look', onclick: () => look(f.page)}, 'Look closely') : '';
  const isReady = () => shown && !broken && ready() && (!looked || looked.checked);
  function sync() { if (!built) return; if (looked) looked.disabled = !shown || broken; yes.disabled = !isReady() || (r.kind === 'PAGE_SELECT' && !!d.on_its_own); if (reqChanges) reqChanges.disabled = !isReady(); hint.hidden = isReady();
    if (pick) { pick.disabled = !isReady(); if (pick.disabled) pick.checked = false; const p = picks.get(r.id); if (p && p.ready) p.ready(); } }
  const body = () => ({id: r.id, request_sha256: r.request_sha256, ...(byPicture ? {shown: shown && !broken} : {looked: !!(looked && looked.checked)})});
  const send = answer => async () => { msg.className = 'muted'; msg.textContent = ''; try {
    const payload = {...body(), answer};
    for (const [k, i] of Object.entries(extra)) { if (k === '_revision_scope') { const rs = i(); if (answer === 'REQUEST_CHANGES' && rs) payload.revision_scope = rs; } else if (k === '_tails') { if (answer === 'CONFIRM') payload.tails = i(); } else payload[k] = i.value; }
    await human('/human/decision', payload);
    notice(answer === 'CONFIRM' ? 'Confirmed: ' + title.replace(/\?$/, '') : answer === 'REQUEST_CHANGES' ? 'Changes requested. Submitted result kept in history.' : 'Declined.', 'ok'); msg.className = 'ok'; msg.textContent = 'Recorded. Updating the Inbox…'; await inbox(); project().catch(() => {}); } catch (e) { tell(msg, e, '', ' Open the Inbox again to check the current status.'); } };
  yes.onclick = send('CONFIRM'); if (reqChanges) reqChanges.onclick = send('REQUEST_CHANGES'); no.onclick = send('DECLINE');
  const card = el('article', {class: 'card dcard' + (focused ? ' sel' : ''), id: r.id, 'data-decision': r.kind, 'data-group': group},
    pick ? el('div', {class: 'dcard-pick'}, pick) : el('div', {class: 'dcard-pick'}),
    media ? el('div', {class: 'dcard-media'}, media) : '',
    el('div', {class: 'dcard-body'}, el('div', {class: 'dcard-kind'}, {pages: 'Page', story: 'Story and library', visuals: 'Visuals', orders: 'Work order'}[group] || 'Decision', ' · ', r.requested_by === 'HUMAN' ? 'you asked' : 'your assistant asks'),
      el('h3', {}, title), impact ? el('p', {class: 'impact'}, impact) : '', r.note ? el('p', {class: 'muted'}, 'Your assistant says: ' + r.note) : '', ...kids,
      d.on_its_own ? el('p', {class: 'muted small own'}, 'Answered on its own: ' + d.on_its_own) : '',
      looked ? el('label', {class: 'looked'}, looked, ' I have looked at exactly what I am deciding') : '', hint,
      el('div', {class: 'row'}, ...(r.kind === 'PAGE_SELECT' && d.on_its_own ? [el('button', {class: 'primary decision-look', onclick: () => look(f.page)}, 'Look at it'), no] : [yes, reqChanges, no, lookBtn].filter(Boolean))), more('Details', el('div', {class: 'muted mono'}, `${r.id} · asked by ${r.requested_by}`)), msg));
  if (pick) picks.set(r.id, {box: pick, card, item: () => body()});
  built = true; sync(); return card;
}
