// Read-only proposal scenes; the server remains the sole draft writer.
const compactSection=document.createElement('section');
compactSection.hidden=true;
compactSection.innerHTML='<button type="button" id="compact-balloon">Make compact…</button><small style="display:block">Preview a more compact balloon with the same font, text size, emphasis and padding. Position and manual tail points are kept; a locked width cannot be changed.</small>';
$('editor').prepend(compactSection);
const compactPreviousDraw=draw;
draw=function(){compactPreviousDraw();const b=balloon();compactSection.hidden=!current?.capabilities?.compact_balloon||!b;const btn=$('compact-balloon');btn.disabled=!!b?.locks?.width;btn.title=btn.disabled?'Unlock the width to propose a smaller balloon.':''};
let compactBusy=false;
$('compact-balloon').onclick=async()=>{
 if(compactBusy||drag||(typeof manualBusy!=='undefined'&&manualBusy)||(typeof completionPending!=='undefined'&&completionPending)){$('notice').textContent='Finish the current edit and wait until it has been saved.';return}
 const b=balloon();if(!b)return;
 compactBusy=true;const base=current.head,balloonId=b.id,dialogueHash=b.expressive.text_sha256;
 const d=document.createElement('dialog');d.style.cssText='width:94vw;max-width:1200px;background:#19282f;color:white;border:1px solid #829ba8;border-radius:8px;padding:18px';
 const title=document.createElement('h2');title.textContent='Make compact · '+b.speaker;
 const info=document.createElement('p');info.setAttribute('role','status');info.textContent='Calculating a proposal… Your draft has not been changed.';
 const views=document.createElement('div');views.style.cssText='display:grid;grid-template-columns:repeat(auto-fit,minmax(250px,1fr));gap:16px;max-height:65vh;overflow:auto';
 const close=document.createElement('button');close.textContent='Close';close.onclick=()=>{d.close();d.remove()};
 const apply=document.createElement('button');apply.textContent='Apply proposal';apply.disabled=true;
 d.append(title,info,views,close,document.createTextNode(' '),apply);document.body.append(d);d.showModal();d.addEventListener('keydown',event=>event.stopPropagation());d.addEventListener('close',()=>d.remove(),{once:true});
 try{
  const request={operation:'PREVIEW_COMPACT_BALLOON',base_hash:base.hash,revision:base.revision,balloon_id:balloonId,dialogue_hash:dialogueHash};
  const response=await fetch('/human/action',{method:'POST',signal:AbortSignal.timeout(15000),headers:{'Content-Type':'application/json','X-Session':window.LOCAL_SESSION},body:JSON.stringify(request)}),result=await response.json();
  if(!response.ok)throw Error(result.error);
  if(!d.isConnected)return;
  if(current.head.hash!==base.hash||current.head.revision!==base.revision)throw Error('The draft has changed. Close this window and calculate a new proposal.');
  if(result.status!=='PROPOSAL'){info.textContent=result.message;return}
  const p=result.proposal,reg=current.state.registration,panel=reg.panels[b.panel],o=panel.origin_bleed_pt,dimensions=panel.dimensions_pt;
  const bounds=[current.scene,result.scene].map(sc=>sc.items.find(i=>i.id===balloonId)?.bbox_pt).filter(Boolean);
  const vx=Math.min(o[0]-6,...bounds.map(r=>o[0]+r[0]-6)),vy=Math.min(o[1]-6,...bounds.map(r=>o[1]+r[1]-6));
  const vw=Math.max(o[0]+dimensions[0]+6,...bounds.map(r=>o[0]+r[0]+r[2]+6))-vx,vh=Math.max(o[1]+dimensions[1]+6,...bounds.map(r=>o[1]+r[1]+r[3]+6))-vy;
  function show(label,scene){const box=document.createElement('section'),heading=document.createElement('h3');heading.textContent=label;const svg=elem('svg',{viewBox:`${vx} ${vy} ${vw} ${vh}`,role:'img','aria-label':label+' · registered panel with lettering'});svg.style.cssText='width:100%;max-height:55vh;background:#12191e';const r=reg.art_rect_bleed_pt;svg.append(elem('image',{href:'/art',x:r[0],y:r[1],width:r[2],height:r[3]}));const parsed=new DOMParser().parseFromString(scene.svg,'image/svg+xml');for(const n of [...parsed.documentElement.children])svg.append(document.importNode(n,true));const item=scene.items.find(i=>i.id===balloonId);if(item){const[x,y,w,h]=item.bbox_pt;svg.append(elem('rect',{x:o[0]+x,y:o[1]+y,width:w,height:h,fill:'none',stroke:'#54bfff','stroke-width':.6,'stroke-dasharray':'2 2'}))}box.append(heading,svg);return box}
  views.append(show('Current',current.scene),show('Proposal',result.scene));
  info.textContent=`${p.area_reduction_percent.toFixed(1)}% smaller enclosing area · ${p.font_size_pt} pt text · ${p.padding_pt} pt padding. Same text and typography. ${p.compact_layout?'Shape and line breaks were fitted together; any unlocked extra space in the balloon body was removed. ':''}${p.validation_review_required?'Note: the changed outline causes new or larger placement or tail findings. This is only an editable draft proposal; review the tail afterwards.':'Existing findings may remain. No new or worse hard findings were measured.'} The search is limited; a better fit may exist.`;
  if(p.validation_review_required){apply.textContent='Apply to draft (check the findings afterwards)';const details=document.createElement('details'),summary=document.createElement('summary'),body=document.createElement('pre');summary.textContent='Show changed findings and measurements';body.textContent=JSON.stringify(p.changed_findings,null,2);details.append(summary,body);views.after(details)}
  apply.disabled=false;
  apply.onclick=async()=>{apply.disabled=true;try{if(current.head.hash!==base.hash||current.head.revision!==base.revision)throw Error('The draft has changed. Calculate a new proposal.');const result=await act('APPLY_COMPACT_BALLOON',{balloon_id:balloonId,dialogue_hash:dialogueHash,proposal_hash:resultHash});if(result){d.close();$('notice').textContent='Compact proposal saved. Text and font are unchanged. Undo reverts the whole change.'}else{info.textContent=$('notice').textContent+' · Close and calculate a new proposal.'}}catch(error){info.textContent=error.message}finally{if(d.isConnected)apply.disabled=false}};
  const resultHash=result.proposal_hash;
 }catch(error){if(d.isConnected)info.textContent=error.message}finally{compactBusy=false}
};
if(current)draw();
