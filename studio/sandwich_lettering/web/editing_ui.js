/* WP05 P1: reset to defaults, several balloons at once, automatic placement and line-break choices (docs/LETTERING-EDITING.md). */
const editingPost=async q=>{const r=await ask('/human/action',{method:'POST',signal:AbortSignal.timeout(30000),headers:{'Content-Type':'application/json','X-Session':window.LOCAL_SESSION},body:JSON.stringify({base_hash:current.head.hash,revision:current.head.revision,...q})});const j=await r.json();if(!r.ok)throw Error(why(j.error));return j};
const editingNode=(tag,attrs={},...kids)=>{const n=document.createElement(tag);for(const[k,v]of Object.entries(attrs))k==='onclick'||k==='onchange'?n[k]=v:n.setAttribute(k,v);for(const c of kids)n.append(c);return n};
const multi=new Set();

/* One balloon: reset, line breaks. */
const oneBalloon=editingNode('section',{id:'balloon-editing'},editingNode('h2',{},'Defaults and line breaks'),
  editingNode('button',{id:'reset-defaults',type:'button',title:'Style, emphasis, font, size, width, body size and tail back to the defaults of a new page. Locked parts and the position stay.',onclick:()=>act('RESET_BALLOON_DEFAULTS')},'Reset to defaults'),' ',
  editingNode('button',{id:'reflow-options',type:'button',title:'The line breaks this balloon can have at its width',onclick:async()=>{const box=$('reflow-list');box.replaceChildren('Looking…');try{const b=balloon(),r=await editingPost({operation:'REFLOW_OPTIONS',balloon_id:b.id});
    box.replaceChildren(...r.options.map((o,k)=>editingNode('div',{class:'reflow-option'},editingNode('pre',{},o.lines.join('\n')),editingNode('button',{type:'button',onclick:()=>act('APPLY_REFLOW',{lines:o.lines})},(JSON.stringify(o.lines)===JSON.stringify(r.current)?'In use · ':'')+`Use these ${o.line_count} lines`))))}catch(e){box.replaceChildren(e.message)}}},'Line breaks…'),
  editingNode('div',{id:'reflow-list'}));
$('editor').append(oneBalloon);

/* Several balloons: one change, one revision, one Undo. */
const sel=(id,opts)=>editingNode('select',{id},...opts.map(([v,t])=>editingNode('option',{value:v},t)));
const several=editingNode('section',{id:'several-balloons'},editingNode('h2',{},'Several balloons'),editingNode('p',{},'Tick balloons, choose a change, look at the preview, then apply it. It is saved as one revision: one Undo takes all of it back.'),
  editingNode('div',{id:'multi-list'}),
  editingNode('p',{},editingNode('label',{},editingNode('input',{type:'checkbox',id:'multi-reset'}),' Reset to defaults'),' ',
    sel('multi-text-style',[['','text style: unchanged'],['REGULAR','Regular'],['BOLD','Bold'],['ITALIC','Italic'],['BOLD_ITALIC','Bold italic']]),' ',
    sel('multi-balloon-style',[['','balloon style: unchanged'],['NORMAL','Normal'],['JAGGED','Jagged'],['WHISPER','Whisper'],['CAPTION','Caption box (no tail)']]),' ',
    editingNode('input',{id:'multi-size',type:'number',min:'6',max:'24',step:'0.5',placeholder:'size pt',title:'Text size in points; 0 for the page default; empty: unchanged'}),' ',
    editingNode('label',{},editingNode('input',{type:'checkbox',id:'multi-lock'}),' Lock position')),
  editingNode('p',{},editingNode('button',{id:'multi-preview',type:'button',onclick:()=>severalPreview()},'Preview'),' ',editingNode('button',{id:'multi-apply',type:'button',onclick:()=>severalApply()},'Apply to the ticked balloons')),
  editingNode('div',{id:'multi-result'}),
  editingNode('h2',{},'Placement'),editingNode('p',{},'Places the balloons nobody has placed yet (not moved by you, not locked), mechanically, where they cover least of the other balloons, the protected regions and the speakers. Undo takes it back.'),
  editingNode('button',{id:'auto-place',type:'button',onclick:()=>act('AUTO_PLACE')},'Place automatically'));
$('tray').after(several);
function severalChange(){const c={};if($('multi-reset').checked)c.reset=true;if($('multi-text-style').value)c.text_style=$('multi-text-style').value;if($('multi-balloon-style').value)c.balloon_style=$('multi-balloon-style').value;
  const z=$('multi-size').value.trim();if(z!=='')c.font_size_micropt=Number(z)===0?null:Math.round(Number(z)*1e6);if($('multi-lock').checked)c.lock=['position'];return{balloon_ids:[...multi],changes:c}}
async function severalPreview(){const box=$('multi-result');try{const r=await editingPost({operation:'PREVIEW_BATCH_EDIT',...severalChange()}),f=r.findings;
  box.replaceChildren(editingNode('p',{},`${r.balloons.length} balloon(s). Hard findings ${f.hard_before} → ${f.hard_after}, warnings ${f.warnings_before} → ${f.warnings_after}. Nothing saved yet.`),
    ...f.added.map(x=>editingNode('div',{class:'warning'},`new: ${x[0]} · ${x[1]} · ${x[2].join(', ')}`)),...f.removed.map(x=>editingNode('div',{},`gone: ${x[0]} · ${x[1]} · ${x[2].join(', ')}`)))}catch(e){box.replaceChildren(e.message)}}
async function severalApply(){const j=await act('BATCH_EDIT',severalChange());if(j){multi.clear();$('multi-result').replaceChildren('Applied as one revision.')}}
const drawBeforeEditing=draw;
draw=function(){drawBeforeEditing();if(!current?.state)return;const list=$('multi-list');list.replaceChildren(...current.state.balloons.map(b=>editingNode('label',{style:'display:block'},editingNode('input',{type:'checkbox','data-multi':b.id,...(multi.has(b.id)?{checked:''}:{}),onchange:ev=>{ev.target.checked?multi.add(b.id):multi.delete(b.id);$('multi-apply').disabled=!multi.size;$('multi-preview').disabled=!multi.size}}),` ${b.order}. ${b.speaker} — ${b.text.slice(0,40)}`)));
  for(const id of [...multi])if(!current.state.balloons.some(b=>b.id===id))multi.delete(id);$('multi-apply').disabled=!multi.size;$('multi-preview').disabled=!multi.size;
  const b=balloon();$('reflow-options').disabled=!b||b.text.split(' ').length<3;if(!b)$('reflow-list').replaceChildren()};
if(current)draw();
