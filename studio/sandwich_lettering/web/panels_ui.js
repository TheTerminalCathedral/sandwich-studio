/* WP05 P1: panel size (docs/PANEL-BORDERS.md). The art of one panel at 25 to 100 percent of its largest fit, centred in its slot; the artwork itself is not changed. */
const panelSize=document.createElement('section');panelSize.id='panel-size';
panelSize.innerHTML='<h2>Panel size</h2><p><select id="panel-size-panel"></select> <input id="panel-size-percent" type="number" min="25" max="100" step="1" value="100" title="25 to 100 percent of the largest size that fits the panel"> % <button id="panel-size-apply" type="button">Apply size</button> <button id="panel-size-reset" type="button">As drawn</button></p><p><small>Shrinks the art of the panel inside its frame, on white. A border drawn on that panel is cleared: set the size first, then the border. Undo takes it back.</small></p>';
$('tray').after(panelSize);
$('panel-size-apply').onclick=()=>act('SCALE_PANEL_IMAGE',{panel:$('panel-size-panel').value,percent:Math.round(Number($('panel-size-percent').value))});
$('panel-size-reset').onclick=()=>act('SCALE_PANEL_IMAGE',{panel:$('panel-size-panel').value,percent:null});
const drawBeforePanels=draw;
draw=function(){drawBeforePanels();if(!current?.state)return;const sel=$('panel-size-panel'),keep=sel.value,scales=current.state.panel_image_scales||{};sel.replaceChildren(...Object.keys(current.state.registration.panels).map(p=>{const o=document.createElement('option');o.value=p;o.textContent=p+(scales[p]?` (${scales[p].percent} %)`:'');return o}));if(keep)sel.value=keep};
if(current)draw();
