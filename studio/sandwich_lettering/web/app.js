/* Reduced from the shared lettering editor's app.js: load / act / draw, selection, drag-move. */
const $=id=>document.getElementById(id),NS='http://www.w3.org/2000/svg';let current,selected=null,drag=null;
/* A failed fetch means the editor service is gone; an undefined refusal means it was restarted and this tab is old. */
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
  "FINAL_RECORD_FIELDS_REQUIRED": "Fill in all three fields first.",
  "STATE_CONFLICT_STALE_WRITE": "The page changed in the meantime, so your edit was not saved. Reload and try again.",
  "COMPONENT_LOCKED": "This property is locked.",
  "HISTORY_EMPTY": "There is nothing more to undo or redo.",
  "COMPACT_PROPOSAL_STALE": "The draft has changed. Calculate a new proposal.",
  "STALE_DRAFT_HASH": "The saved draft does not match its record. Reload; if the problem persists, restore a backup.",
  "EDITOR_IS_CLOSING": "The editor is closing, so nothing was changed. Open the page again in the Studio.",
  "PAGE_DRAFT_WRITER_ALREADY_RUNNING": "Another lettering editor has this page open. Close it first."
};
const why = m => { const c = String(m).split(/[:\s]/)[0]; return WHY[c] ? `${WHY[c]} (${c})` : m; };
const ask=async(...a)=>{try{return await fetch(...a)}catch(error){throw Error(error.name==='TimeoutError'?'The editor is taking too long to respond. Reload this tab.':'SERVICE_GONE')}};
const serviceMessage=e=>e.message==='SERVICE_GONE'?'EDITOR STOPPED: the lettering editor is not responding. Your last change may not have been saved, but all earlier changes were. Go to Sandwich Studio, press Restart editor, then reload this tab.':(!e.message||e.message==='undefined')?'The editor was restarted after this tab was opened. Reload this tab to continue from the saved revision.':e.message;
const balloon=()=>current?.state?.balloons?.find(b=>b.id===selected);
async function load(){try{const response=await ask('/api/state',{signal:AbortSignal.timeout(30000)});const j=await response.json();if(!response.ok||j.error)throw Error(j.error||'Page could not be loaded.');if(!j.state||!j.scene||!j.head)throw Error('Incomplete editor response. The saved draft is unchanged.');current=j;draw()}catch(error){$('status').textContent='Loading failed · try Reload';throw Error(serviceMessage(error))}}
async function act(operation,more={}){if(!current){$('notice').textContent='The page is still loading. Try again in a moment.';return}if(['UNDO','REDO'].includes(operation)||(operation==='SET_LOCK'&&!more.locked))$('notice').textContent='Working… If this removes a lock, answer the window “Sandwich Studio - your decision” on your desktop.';try{const b=balloon();const q={operation,base_hash:current.head.hash,revision:current.head.revision,...(b?{balloon_id:b.id,dialogue_hash:b.expressive.text_sha256}:{}),...more};const r=await ask('/human/action',{method:'POST',headers:{'Content-Type':'application/json','X-Session':window.LOCAL_SESSION},body:JSON.stringify(q)});const j=await r.json();if(!r.ok)throw Error(why(j.error));$('notice').textContent='Working draft saved as a new revision. Not approved.';if(j.state&&j.scene){if(!current||j.head.revision>=current.head.revision){current=j;draw()}}else await load();return j}catch(e){if(current?.state&&current?.scene)draw();$('notice').textContent=serviceMessage(e)}}
function elem(n,a){const v=document.createElementNS(NS,n);for(const[k,x]of Object.entries(a))v.setAttribute(k,x);return v}
function draw(){if(!current?.state||!current?.scene)return;const s=current.state,sc=current.scene,p=$('page');p.replaceChildren();const r=s.registration.art_rect_bleed_pt;p.append(elem('image',{href:'/art',x:r[0],y:r[1],width:r[2],height:r[3]}));const g=elem('g',{id:'lettering'});const parsed=new DOMParser().parseFromString(sc.svg,'image/svg+xml');for(const n of [...parsed.documentElement.children])g.append(document.importNode(n,true));p.append(g);for(const i of sc.items){const[o,z]=s.registration.panels[i.panel].origin_bleed_pt,[x,y,w,h]=i.bbox_pt;p.append(elem('rect',{x:o+x,y:z+y,width:w,height:h,class:'hit'+(i.id===selected?' selected':''),'data-id':i.id}))}
 $('status').textContent=`Revision ${current.head.revision} · ${sc.hard_findings} hard findings · ${sc.warnings} warnings`;$('undo').disabled=!current.head.undo.length;$('redo').disabled=!current.head.redo.length;$('tray').replaceChildren();for(const b of s.balloons){const btn=document.createElement('button');btn.textContent=`${b.order}. ${b.speaker} — ${b.text}`;btn.onclick=()=>{selected=b.id;draw()};$('tray').append(btn)}const b=balloon();$('editor').hidden=!b;$('selected').textContent=b?b.id+' · '+b.speaker:(s.balloons.length?'Select a balloon':'Silent page');if(b){$('width').value=b.width_micropt/1e6;$('geometry').textContent=`origin_micropt ${JSON.stringify(b.origin_micropt)}\nwidth_micropt  ${b.width_micropt}\nprotected      ${JSON.stringify(b.protected_properties)}`;$('provenance').textContent=JSON.stringify({receipts:current.provenance},null,2)}
 $('identity').textContent=`Revision ${current.head.revision}\nState ${current.head.hash}\nArt ${s.registration.source.sha256}`;renderFindings(sc);const rv=sc.review;if(rv&&rv.record_foreign){const d=document.createElement('div');d.className='warning';d.textContent='This page carries a review record of another form. It is kept as it is, and no finding can be kept on this page.';$('findings').append(d)}if(rv&&rv.carried.length){const d=document.createElement('div');d.textContent=`${rv.carried.length} review decisions match no finding of this check as it is now: they came with the page, from an earlier check, or their finding has gone away. They are kept unchanged and keep nothing here.`;$('findings').append(d);for(const id of rv.carried){const x=document.createElement('div');x.className='warning';x.textContent=`carried decision ${id.slice(0,12)}… `;const k=document.createElement('button');k.textContent='Reopen';k.title='Remove this carried decision from the draft';k.onclick=()=>act('REVIEW_REOPEN',{finding_id:id});x.append(k);$('findings').append(x)}}}
$('width').onchange=()=>act('RESIZE',{width_micropt:Math.round(Number($('width').value)*1e6)});
$('undo').onclick=()=>act('UNDO');$('redo').onclick=()=>act('REDO');$('reload').onclick=()=>{if(drag||(typeof manualBusy!=='undefined'&&manualBusy)){$('notice').textContent='Finish the current edit first.';return}window.location.reload()};
$('save').onclick=async()=>{const button=$('save');button.disabled=true;try{const r=await act('EXPORT');if(!r)return;$('preview').href=r.preview_url;$('preview').hidden=false;$('preview').textContent=`Open exported preview (revision ${r.revision})`;$('notice').textContent=`Saved revision ${r.revision} created (state ${r.state_hash.slice(0,12)}…); preview exported. Not approved, not SELECTED or FINAL.`}finally{button.disabled=false}};
function point(ev){return new DOMPoint(ev.clientX,ev.clientY).matrixTransform($('page').getScreenCTM().inverse())}
if($('back').getAttribute('href'))$('back').hidden=false;
load().catch(e=>$('notice').textContent=e.message);
const manualScript=document.createElement('script');manualScript.async=false;manualScript.src='/manual_editor.js';document.body.append(manualScript);
const panelsScript=document.createElement('script');panelsScript.async=false;panelsScript.src='/panels.js';document.body.append(panelsScript);  /* WP05 P1: panel size */

/* Phase 2B: layers and connections — carried over from the shared lettering editor's app.js. */
const bubbleFeatureControls=document.createElement('section');bubbleFeatureControls.id='bubble-feature-controls';bubbleFeatureControls.hidden=true;
bubbleFeatureControls.innerHTML='<h2>Layers and connection</h2><p><button id="bubble-front">To front</button> <button id="bubble-forward">Forward</button> <button id="bubble-backward">Backward</button> <button id="bubble-back">To back</button></p><label><input type="checkbox" id="bubble-connect"> Allow connection</label><p id="bubble-connection-status"></p><button id="bubble-disconnect">Disconnect</button><details><summary>About connections</summary><p>Move the tail tip into another balloon\'s actual shape. Only compatible fill/stroke shapes join. Move the tip out again, or disconnect here. Text and handles stay separate. A joined shape is painted once, at its frontmost member\'s layer.</p></details>';
$('editor').append(bubbleFeatureControls);
for(const [id,op] of [['bubble-front','BRING_TO_FRONT'],['bubble-back','SEND_TO_BACK'],['bubble-forward','BRING_FORWARD'],['bubble-backward','SEND_BACKWARD']])$(id).onclick=()=>act(op);
$('bubble-connect').onchange=()=>act($('bubble-connect').checked?'CONNECT_BUBBLES':'DISCONNECT_BUBBLES');$('bubble-disconnect').onclick=()=>act('DISCONNECT_BUBBLES');
const bubbleFeaturePreviousDraw=draw;
draw=function(){bubbleFeaturePreviousDraw();const f=current?.scene?.bubble_features,b=balloon();bubbleFeatureControls.hidden=!f?.supported||!b;if(!f?.supported)return;
 if(b){const c=current.state.bubble_connections?.[b.id];$('bubble-connect').checked=!!c?.enabled;const target=f.connections[b.id],incoming=Object.entries(f.connections).filter(([source,target])=>target===b.id).map(([source])=>source);$('bubble-connection-status').textContent=target?'Joined contour with '+target:incoming.length?'Receives a connection from '+incoming.join(', ')+'. Select that balloon to disconnect.':c?.enabled?'No active connection — move the tail tip into the other balloon\'s white shape.':'Connection off';$('bubble-disconnect').disabled=!c?.enabled;}
 const p=$('page');p.querySelectorAll('.hit').forEach(q=>q.remove());p.querySelector('#bubble-feature-hit-layer')?.remove();
 const hits=elem('g',{id:'bubble-feature-hit-layer'});for(const id of f.order){const shape=f.hit_shapes[id];if(shape)hits.append(elem('path',{d:shape.d,transform:`translate(${shape.xy[0]} ${shape.xy[1]})`,fill:'transparent',stroke:'none','pointer-events':'fill','data-id':id,class:'hit'}));}
 p.insertBefore(hits,$('manual-handles')||null);
};
if(current)draw();

/* Phase 2B: whole-balloon face controls — same HUMAN expressive action as the shared editor; only qualified faces are enabled. */
const weightControls=document.createElement('p');weightControls.id='face-controls';
weightControls.innerHTML='<button id="whole-bold" type="button">Bold</button> <button id="whole-italic" type="button">Italic</button> <button id="whole-regular" type="button">Regular</button> <label style="display:inline">Style <select id="single-balloon-style"><option value="NORMAL">Normal</option><option value="JAGGED">Jagged</option><option value="WHISPER">Whisper</option><option value="CAPTION">Caption box (no tail)</option></select></label><small style="display:block" id="face-note">This balloon only.</small>';
$('editor').prepend(weightControls);
for(const [id,style] of [['whole-bold','BOLD'],['whole-italic','ITALIC'],['whole-regular','REGULAR']])$(id).onclick=()=>{const b=balloon();if(b)act('SET_TEXT_STYLE',{start:0,end:[...b.text].length,style})};
$('single-balloon-style').onchange=()=>{const b=balloon();if(b)act('SET_BALLOON_STYLE',{style:$('single-balloon-style').value})};
const drawBeforeFaces=draw;
draw=function(){drawBeforeFaces();const b=balloon();if(!b||!current.scene.typography)return;const t=current.scene.typography.find(t=>t.id===b.id),faces=current.catalog[t.font_family[0]].faces;$('single-balloon-style').value=b.expressive.balloon_style||'NORMAL';for(const [id,style] of [['whole-bold','BOLD'],['whole-italic','ITALIC']]){const ok=faces[style]?.qualification==='QUALIFIED_FOR_TEST_USE';$(id).disabled=!ok;$(id).title=ok?'Qualified '+style+' face · this balloon only':'This exact face is not qualified.'}};

/* Phase 2C: compact-balloon proposal dialog, loaded exactly like the shared editor loads it. */
const compactScript=document.createElement('script');compactScript.async=false;compactScript.src='/compact.js';document.body.append(compactScript);
/* WP05 P1: reset, several balloons, placement, line breaks. */
const editingScript=document.createElement('script');editingScript.async=false;editingScript.src='/editing.js';document.body.append(editingScript);

// Findings in plain words (issue #61): what triggered each one and where to look, with its code in the details; select
// several and keep them on purpose in one deliberate step. Keeping accepts nothing and waives no check; each stays listed.
const EXPLAIN={TEXT_OVERFLOW:'The words do not fit inside the balloon. Make the balloon wider or taller, or the text shorter or smaller.',PANEL_BOUNDARY_VIOLATION:'A balloon reaches outside its panel. Move it inside the panel, or keep it if it is meant to break out.',TAIL_PANEL_BOUNDARY_VIOLATION:'A balloon tail leaves its panel.',TAIL_TIP_INSIDE_OWN_BODY:'The tail points back into its own balloon, so it points at nobody.',AMBIGUOUS_SPEAKER_OWNERSHIP:'The tail points closer to somebody else than to the person who speaks.',TAIL_LOCALITY_POLICY_UNRESOLVED:'The tail is long. Check that it is still clear who speaks.',BALLOON_COLLISION:'Two balloons overlap.',TAIL_BALLOON_COLLISION:'A tail runs through another balloon.',PROTECTED_CONTENT_COLLISION:'A balloon covers something marked as important in the artwork, such as a face.',TAIL_PROTECTED_CONTENT_COLLISION:'A tail runs over something marked as important in the artwork.',CONNECTED_TEXT_OVERLAP:'The text of connected balloons runs into each other.',READING_ORDER_RISK:'The balloons may be read in the wrong order: check left to right, top to bottom.',STALE_FONT_FACE:'A font file changed since the page was checked. Look at the text again.',UNSUPPORTED_STATE_FEATURE:'The page uses something this version cannot draw. It is fixed, not kept.',TEXT_STYLE_WRAP_CHANGED:'Bold or italic text changed where the lines break.',TEXT_STYLE_BOUNDED_REFLOW:'Bold or italic text needed a new line layout to fit.',REGION_PROPOSAL_REVIEW_REQUIRED:'Panel and balloon areas were proposed and need a look.',BORDER_ASSET:'A panel border picture needs a look.',CONNECTION_CYCLE_REJECTED:'Connected balloons would form a circle; the connection was not made.',CONNECTION_PAINT_INCOMPATIBLE:'These balloons cannot be drawn as one connected shape.',CONNECTION_TARGET_UNAVAILABLE:'A connected balloon is missing.'};
function renderFindings(sc){
  const box=$('findings'),pick=new Set(),node=(t,a={},...k)=>{const e=document.createElement(t);for(const[x,v]of Object.entries(a))if(v!=null)e.setAttribute(x,v);e.append(...k);return e};
  box.replaceChildren();const eligible=sc.findings.filter(f=>f.finding_id&&f.code!=='UNSUPPORTED_STATE_FEATURE'&&!f.review?.state);
  const keep=node('button',{type:'button',disabled:''},'Keep the selected on purpose'),count=node('span',{class:'muted','aria-live':'polite'},'');
  const sync=()=>{keep.disabled=!pick.size;keep.textContent=pick.size?`Keep ${pick.size} selected on purpose`:'Keep the selected on purpose';count.textContent=pick.size?`${pick.size} selected`:''};
  keep.onclick=()=>act('REVIEW_KEEP_SELECTED',{finding_ids:[...pick]});
  if(eligible.length>1){const all=node('input',{type:'checkbox','aria-label':'Select every finding that can be kept'});all.onchange=()=>{box.querySelectorAll('input.finding-pick').forEach(c=>{c.checked=all.checked;c.checked?pick.add(c.dataset.id):pick.delete(c.dataset.id)});sync()};box.append(node('div',{class:'finding-bar'},node('label',{},all,' Select all'),' ',count,' ',keep,node('div',{class:'muted'},'Keeping a finding says you mean the page to look like this. It accepts nothing, waives no check and stays listed; Reopen takes it back.')))}
  for(const f of sc.findings){const d=node('div',{class:'warning'}),r=f.review?.state,plain=EXPLAIN[f.code]||'The checks noticed something here.';
    if(eligible.includes(f)&&eligible.length>1){const c=node('input',{type:'checkbox',class:'finding-pick','data-id':f.finding_id,'aria-label':'Select: '+plain});c.onchange=()=>{c.checked?pick.add(f.finding_id):pick.delete(f.finding_id);sync()};d.append(c,' ')}
    d.append(node('span',{},`${plain}${f.objects&&f.objects.length?' · '+f.objects.join(', '):''}`+(r==='KEPT_INTENTIONAL'?' · kept on purpose (accepts nothing)':r==='STALE'?' · kept earlier, changed since: look again':'')));
    const x=node('details',{class:'finding-explain'},node('summary',{},'Explain'),node('div',{},plain),node('div',{},`Where: ${f.panel?'panel '+f.panel:'the page'}${f.objects&&f.objects.length?', '+f.objects.join(', '):''}.`),node('div',{class:'mono'},`${f.level} · ${f.code}`));d.append(' ',x);
    if(f.finding_id&&(f.code!=='UNSUPPORTED_STATE_FEATURE'||r)){const k=node('button',{type:'button',title:r?'Show it as an open finding again':'Mark this finding as intended: you decide how the page looks. It accepts nothing and waives no check; it stays listed.'},r?'Reopen':'Keep on purpose');k.onclick=()=>r?act('REVIEW_REOPEN',{finding_id:f.finding_id}):act('REVIEW_KEEP_INTENTIONAL',{finding_id:f.finding_id});d.append(' ',k)}
    box.append(d)}
  sync();
}
