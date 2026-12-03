"""Font-agnostic expressive metadata/mechanics. No semantic inference, font acquisition or OS lookup.

Copied from the shared lettering editor; Phase 1 changes: font qualification evidence and the B3
tail source are read from explicit project/product paths; long-dialogue bounded reflow is not part
of the Phase 1 proof and failed closed; Phase 2A restores it for wrap search; Phase 2B wires the
expressive style mutations into the service (HUMAN browser channel only) and binds product-owned
face qualification receipts to page, corpus, geometry engine and qualification script as well."""
import copy,hashlib,itertools,math,io,time,ast,contextvars
from contextlib import contextmanager
from functools import lru_cache
E=None;CATALOG={};FACE_CACHE={};SOURCE_BINDING_HASH=None
_CHECKED=contextvars.ContextVar('faces_checked_in_this_command',default=None)
GLYPH_CACHE={};FIT_CACHE={}
STYLES=('REGULAR','BOLD','ITALIC','BOLD_ITALIC');BODY_STYLES=('NORMAL','JAGGED','WHISPER')
def text_hash(t):return hashlib.sha256(t.encode()).hexdigest().upper()
def bind(engine):
 global E,CATALOG,SOURCE_BINDING_HASH
 E=engine
 # Explicit upstream manifests + existing exact Regular qualification, never family-name OS matching.
 # Phase 1: every path is project-relative and confined to the project root (E.P); the catalog stores relative paths only.
 cfg=E.read(E.HERE/'FONT_SOURCE_BINDING.json');SOURCE_BINDING_HASH=E.sha(E.HERE/'FONT_SOURCE_BINDING.json');evidence=cfg['qualified_regular_evidence'];qualification=E.read(E.P(evidence,'qualified_regular_evidence'))
 records={r['font_sha256']:r for r in qualification}
 for binding in cfg['manifests']:
  manifest=E.P(binding['path'],'font manifest');assert E.sha(manifest)==binding['sha256'],'STALE_FONT_SOURCE_BINDING';base=E.rel(manifest.parent);prov=E.read(manifest);faces={}
  for r in prov['fonts']:
   p=E.P(base+'/'+r['filename'],'font file');assert E.sha(p)==r['sha256']
   key=r['style'].upper().replace(' ','_');key='BOLD_ITALIC' if key in ('BOLDITALIC','BOLD_ITALIC') else key
   faces[key]={'asset_id':'FONT_'+r['sha256'],'sha256':r['sha256'],'path':E.rel(p),'family':prov['family'],'style':r['style'],'version':prov.get('release',prov.get('version')),'source':r['source_url'],'provenance_path':base+'/PROVENANCE.json','provenance_sha256':E.sha(E.P(base+'/PROVENANCE.json')),'license_path':base+'/OFL.txt','license_sha256':E.sha(E.P(base+'/OFL.txt')),'qualification':'QUALIFIED_FOR_TEST_USE' if r['sha256'] in records else 'AVAILABLE_FACE_QUALIFICATION_REQUIRED','qualification_receipt':evidence if r['sha256'] in records else None}
   ft=E.TTFont(p);faces[key].update(version=ft['name'].getDebugName(5),postscript_name=ft['name'].getDebugName(6),units_per_em=ft['head'].unitsPerEm,face_index=0,qualification_evidence_sha256=E.sha(E.P(evidence)) if r['sha256'] in records else None);ft.close()
  family_id='FAMILY_'+faces['REGULAR']['sha256'];CATALOG[family_id]={'family_id':family_id,'family':prov['family'],'faces':faces}
 # Local technical face qualification extends availability, never project appointment.
 extra=E.HERE/'BOLD_FACE_QUALIFICATION.json'
 if extra.exists():
  receipt=E.read(extra)
  for family in CATALOG.values():
   for record in family['faces'].values():
    proof=receipt.get('faces',{}).get(record['sha256'])
    if proof and proof['status']=='QUALIFIED_FOR_TEST_USE':
     assert proof['provenance_sha256']==record['provenance_sha256'] and proof['license_sha256']==record['license_sha256'],'STALE_FACE_QUALIFICATION'
     assert proof['engine_sha256']==E.sha(__file__),'STALE_FACE_QUALIFICATION_ENGINE'
     if receipt.get('schema')=='SANDWICH_FACE_QUALIFICATION/v1':
      # Phase 2B: product-owned receipts are also bound to the geometry engine, the qualification script,
      # the page and its exact dialogue corpus; any change makes the receipt stale.
      assert receipt.get('page')==E.PAGE,'STALE_FACE_QUALIFICATION_PAGE'
      assert proof.get('geometry_engine_sha256')==E.sha(E.__file__),'STALE_FACE_QUALIFICATION_GEOMETRY_ENGINE'
      assert proof.get('qualification_script_sha256')==E.sha(E.PACKAGE/'qualify_faces.py'),'STALE_FACE_QUALIFICATION_SCRIPT'
      assert proof.get('corpus_sha256')==E.digest(E.dialogue_extensions.corpus(E.ROOT,E.HERE)),'STALE_FACE_QUALIFICATION_CORPUS'
      assert proof.get('face_sha256')==record['sha256'] and len(proof.get('checks',[]))==proof.get('corpus_size'),'STALE_FACE_QUALIFICATION_RECORD'
     record.update(qualification='QUALIFIED_FOR_TEST_USE',qualification_receipt=E.rel(extra),qualification_evidence_sha256=E.sha(extra))
 E.HERE.joinpath('FACE_CATALOG.json').write_bytes(E.canonical(CATALOG))
 # The inherited B3 algorithm remains identical for B1's 16 segments; expressive bodies can have more.
 tree=ast.parse((E.INHERITED/'tail_b3.py').read_text(encoding='utf-8-sig'))
 node=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='tail');code=ast.unparse(node).replace('range(16)','range(len(segs))');code=code.replace('idx = min(range(len(segs)), key=lambda i: math.dist(base.cubic(*segs[i], 0.5), tip))','idx = e.get("attachment_segment_index"); idx = min(range(len(segs)), key=lambda i: math.dist(base.cubic(*segs[i], 0.5), tip)) if idx is None else idx');ns={'base':E.base,'old':E.SimpleNamespace(split=E.split),'math':math};exec(compile(code,'B3_segment_count_adapter','exec'),ns);E.tail_geometry=ns['tail']
def default_family():return next(k for k,v in CATALOG.items() if v['faces']['REGULAR']['sha256']==E.FONT_BINDING['sha256'])
def resolve(state,b,prop):
 table=state.get('expressive_overrides',{}).get(prop,{})
 for key in ('balloon:'+b['id'],'panel:'+b['panel'],'page','project'):
  if key in table:return table[key],key
 return (default_family() if prop=='font_family' else round(E.SIZE*1e6)),'project_default'
@contextmanager
def faces_checked_once():
 """Within one editor command, check the files of each face once, not once for every line the wrap search tries
 (issue #9: hundreds of path resolutions and file hashes ate the interactive time limit and slowed under load)."""
 token=_CHECKED.set(set())
 try:yield
 finally:_CHECKED.reset(token)
def face(family,style,allow_fixture=False):
 r=CATALOG.get(family,{}).get('faces',{}).get(style)
 if not r or r['qualification']!='QUALIFIED_FOR_TEST_USE' and not allow_fixture:raise ValueError('FONT_STYLE_FACE_UNAVAILABLE: '+style)
 checked=_CHECKED.get();key=(family,style)
 if checked is not None and key in checked:return r
 if E.sha(E.P(r['path']))!=r['sha256']:raise ValueError('STALE_FONT_FACE')
 if E.sha(E.P(r['license_path']))!=r['license_sha256'] or E.sha(E.P(r['provenance_path']))!=r['provenance_sha256']:raise ValueError('STALE_FONT_PROVENANCE')
 if r.get('qualification_receipt') and E.sha(E.P(r['qualification_receipt']))!=r['qualification_evidence_sha256']:raise ValueError('STALE_FACE_QUALIFICATION')
 if checked is not None:checked.add(key)
 return r
def normalize(text,spans,start,end,style):
 if type(start)!=int or type(end)!=int or not 0<=start<end<=len(text):raise ValueError('TEXT_STYLE_RANGE_INVALID')
 if style not in (*STYLES,'RESET_TO_INHERITED'):raise ValueError('TEXT_STYLE_INVALID')
 values=['REGULAR']*len(text)
 for r in spans:
  for i in range(r['start'],r['end']):values[i]=r['style']
 values[start:end]=[style if style!='RESET_TO_INHERITED' else 'REGULAR']*(end-start)
 out=[];i=0
 while i<len(values):
  j=i+1
  while j<len(values) and values[j]==values[i]:j+=1
  if values[i]!='REGULAR':out.append({'start':i,'end':j,'style':values[i]})
  i=j
 return out
def validate(state):
 if E.sha(E.HERE/'FONT_SOURCE_BINDING.json')!=SOURCE_BINDING_HASH:raise ValueError('STALE_FONT_SOURCE_BINDING')
 for b in state['balloons']:
  x=b['expressive']
  if x['text_sha256']!=text_hash(b['text']):raise ValueError('TEXT_STYLE_SPAN_STALE')
  previous=0
  family,_=resolve(state,b,'font_family');face(family,'REGULAR')
  for r in x['spans']:
   if type(r['start'])!=int or type(r['end'])!=int or not previous<=r['start']<r['end']<=len(b['text']) or r['style'] not in STYLES:raise ValueError('TEXT_STYLE_RANGE_INVALID')
   previous=r['end'];face(family,r['style'])
  if x['balloon_style'] not in BODY_STYLES:raise ValueError('BALLOON_STYLE_INVALID')
  size,_=resolve(state,b,'font_size_micropt')
  if type(size)!=int or not 6000000<=size<=24000000:raise ValueError('EXPLICIT_SIZE_RESEARCH_ENVELOPE_6_TO_24_PT')
def runs(text,spans,start=0,end=None):
 end=len(text) if end is None else end;cuts=sorted({start,end}|{max(start,min(end,v)) for s in spans for v in (s['start'],s['end'])});out=[]
 for a,b in zip(cuts,cuts[1:]):
  if a==b:continue
  style=next((s['style'] for s in spans if s['start']<=a<s['end']),'REGULAR');out.append({'start':a,'end':b,'style':style,'text':text[a:b]})
 return out
def font_context(record):
 key=record['sha256']
 if key not in FACE_CACHE:
  raw=E.P(record['path']).read_bytes();ft=E.TTFont(io.BytesIO(raw));u=ft['head'].unitsPerEm;hf=E.hb.Font(E.hb.Face(raw));hf.scale=(u,u);E.hb.ot_font_set_funcs(hf)
  FACE_CACHE[key]=(ft,ft.getGlyphSet(),ft.getGlyphOrder(),u,ft.getBestCmap(),hf)
 return FACE_CACHE[key]
def shape_line(text,spans,start,end,family,size,allow_fixture=False):
 output=[];boxes=[];cursor=0
 for run in runs(text,spans,start,end):
  r=face(family,run['style'],allow_fixture);ft,gs,order,u,cmap,hf=font_context(r)
  if any(ord(c) not in cmap for c in run['text']):raise ValueError('FONT_MISSING_GLYPH')
  buf=E.hb.Buffer();buf.add_str(run['text']);buf.guess_segment_properties();E.hb.shape(hf,buf,{'kern':True,'liga':True});glyph=[];local=0
  for info,pos in zip(buf.glyph_infos,buf.glyph_positions):
   if info.codepoint==0:raise ValueError('FONT_MISSING_GLYPH')
   key=(r['sha256'],info.codepoint)
   if key not in GLYPH_CACHE:
    g=gs[order[info.codepoint]];pen=E.SVGPathPen(gs);g.draw(pen);bp=E.BoundsPen(gs);g.draw(bp);GLYPH_CACHE[key]=(pen.getCommands(),bp.bounds)
   path,bounds=GLYPH_CACHE[key];x=cursor+(local+pos.x_offset)*size/u;y=pos.y_offset*size/u
   if bounds:boxes.append([x+bounds[0]*size/u,y+bounds[1]*size/u,x+bounds[2]*size/u,y+bounds[3]*size/u])
   glyph.append({'gid':info.codepoint,'cluster':run['start']+info.cluster,'origin_pt':[x,y],'path':path,'scale':size/u});local+=pos.x_advance
  output.append(dict(run,face_asset_id=r['asset_id'],face_sha256=r['sha256'],glyphs=glyph));cursor+=local*size/u
 box=[min(q[0] for q in boxes),min(q[1] for q in boxes),max(q[2] for q in boxes),max(q[3] for q in boxes)] if boxes else [0,0,0,0]
 return {'runs':output,'ink_pt':box,'width':box[2]-box[0],'height':box[3]-box[1],'advance':cursor,'start':start,'end':end}
def styled_fit(b,width,family,size,allow_fixture=False):
 key=E.digest([b['text'],b['expressive']['spans'],width,family,size,allow_fixture])
 # Verify exact faces even on cached geometry.
 for style in {'REGULAR'}|{r['style'] for r in b['expressive']['spans']}:face(family,style,allow_fixture)
 if key not in FIT_CACHE:
  result=_styled_fit(b,width,family,size,allow_fixture)
  if len(FIT_CACHE)>=128:FIT_CACHE.pop(next(iter(FIT_CACHE)))
  FIT_CACHE[key]=result
 return copy.deepcopy(FIT_CACHE[key])

def _styled_fit(b,width,family,size,allow_fixture=False):
 text=b['text'];spans=b['expressive']['spans'];words=text.split(' ')
 def wraps():
  if len(words)>18:
   from .bounded_reflow import candidates  # Phase 2A: restored (package-relative)
   yield from candidates(text,width,E.PAD,lambda a,z:shape_line(text,spans,a,z,family,size,allow_fixture)['width'],E.wrap_search.check_budget)
   return
  for cuts in itertools.product((False,True),repeat=max(0,len(words)-1)):
   E.wrap_search.check_budget();lines=[];line=words[0]
   for word,cut in zip(words[1:],cuts):
    if cut:lines.append(line);line=word
    else:line+=' '+word
   yield lines+[line]
 options=[]
 for lines in wraps():
  if len(words)>18 and options and len(lines)>len(options[0][3]):break
  E.wrap_search.check_budget();lines=list(lines);ms=[];offset=0
  for line in lines:ms.append(shape_line(text,spans,offset,offset+len(line),family,size,allow_fixture));offset+=len(line)+1
  if max(m['width'] for m in ms)+2*E.PAD>width*.88:continue
  leading=max(size*1.14,max(m['height'] for m in ms)+2);th=(len(ms)-1)*leading+max(m['height'] for m in ms)
  bodyfamily='LONG_SPEECH' if len(words)>=7 else 'SHORT_REPLY'
  for factor in (1,1.08,1.18,1.30,1.45,1.65):
   amin,amax=E.base.FAMILIES[bodyfamily]['aspect'];height=max((th+2*E.PAD)/.92*factor,width/amax)
   if width/height<amin:continue
   pts,segs,poly,_=E.base.projected(bodyfamily,'B','0'*64,[0,0,width,height]);layouts=[]
   for i,m in enumerate(ms):
    x=(width-m['width'])/2;y=(height-th)/2+i*leading+(max(z['height'] for z in ms)-m['height'])/2
    if not all(E.base.pinpoly(v,poly) for v in E.NS['rectpoly']([x-E.PAD,y-E.PAD,m['width']+2*E.PAD,m['height']+2*E.PAD])):break
    layouts.append({'run':m,'x':x,'y':y})
   if len(layouts)==len(ms):options.append((len(lines),max(m['width'] for m in ms)-min(m['width'] for m in ms),height,lines,pts,segs,poly,layouts));break
 if not options:raise ValueError('TEXT_STYLE_NO_LEGAL_FIT')
 _,_,height,lines,pts,segs,poly,ls=min(options,key=lambda a:(a[0],a[1],a[2],a[3]));svg=''
 for l in ls:
  m=l['run'];left,bottom,right,top=m['ink_pt']
  for r in m['runs']:
   for g in r['glyphs']:
    x=l['x']-left+g['origin_pt'][0];y=l['y']+top-g['origin_pt'][1];svg+=f'<path d="{g["path"]}" transform="translate({x:.6f} {y:.6f}) scale({g["scale"]:.9f} {-g["scale"]:.9f})" fill="black"/>'
 pad=min(E.base.clearance(v,poly) for l in ls for v in E.NS['rectpoly']([l['x'],l['y'],l['run']['width'],l['run']['height']]))
 return {'width':width,'height':height,'points':pts,'segments':segs,'polygon':poly,'body_path':E.NS['bodypath'](pts,segs),'glyph_svg':svg,'lines':lines,'line_layout':ls,'font_pt':size,'padding_pt':E.PAD,'minimum_padding_pt':pad}
def fit_balloon(state,b,width):
 family,scope=resolve(state,b,'font_family');size_micropt,size_scope=resolve(state,b,'font_size_micropt');size=size_micropt/1e6
 if not b['expressive']['spans'] and family==default_family() and size==E.SIZE:
  override=b.get('interactive_reflow')
  if override:
   if override['text_sha256']!=text_hash(b['text']) or override['font_sha256']!=E.FONT_BINDING['sha256'] or abs(override['width_micropt']/1e6-width)>.00002 or ' '.join(override['lines'])!=b['text']:raise ValueError('STALE_INTERACTIVE_REFLOW')
   f=copy.deepcopy(E.fit(b['text'],width,b.get('body_scale_ppm',1000000),tuple(override['lines'])))
  else:f=copy.deepcopy(E.fit(b['text'],width,b.get('body_scale_ppm',1000000)))
 else:
  f=styled_fit(b,width,family,size)
  if b.get('body_scale_ppm',1000000)!=1000000:
   old_h=f['height'];new_h=old_h*b['body_scale_ppm']/1e6;shift=(new_h-old_h)/2
   pts,segs,poly,_=E.base.projected('LONG_SPEECH' if len(b['text'].split())>=7 else 'SHORT_REPLY','B','0'*64,[0,0,width,new_h]);f.update(height=new_h,points=pts,segments=segs,polygon=poly,body_path=E.NS['bodypath'](pts,segs));f['glyph_svg']=f'<g transform="translate(0 {shift})">'+f['glyph_svg']+'</g>'
   for l in f['line_layout']:l['y']+=shift
   f['minimum_padding_pt']=min(E.base.clearance(v,poly) for l in f['line_layout'] for v in E.NS['rectpoly']([l['x'],l['y'],l['run']['width'],l['run']['height']]))
 if b['expressive']['balloon_style']=='JAGGED':
  # Fixed 32-point star, canonical phase. Inner ellipse retains the text-bearing core.
  w,original_h=f['width'],f['height'];pts=[];clearance=0
  # Refit the jagged envelope at the same authored text size and requested width.
  # Height is derived, never a reason to shrink text or remove emphasis.
  for extra in range(0,33,2):
   h=original_h+extra;pts=[]
   for i in range(32):
    angle=-math.pi/2+i*math.tau/32;r=1 if i%2==0 else .94;pts.append([w/2+math.cos(angle)*w/2*r,h/2+math.sin(angle)*h/2*r])
   clearance=min(E.base.clearance(v,pts) for l in f['line_layout'] for v in E.NS['rectpoly']([l['x'],l['y']+extra/2,l['run']['width'],l['run']['height']]))
   if clearance>=E.PAD-.02:break
  for l in f['line_layout']:l['y']+=extra/2
  f['height']=h;f['glyph_svg']=f'<g transform="translate(0 {extra/2})">'+f['glyph_svg']+'</g>'
  segs=[]
  for a,z in zip(pts,pts[1:]+pts[:1]):segs.append([a,[a[0]+(z[0]-a[0])/3,a[1]+(z[1]-a[1])/3],[a[0]+(z[0]-a[0])*2/3,a[1]+(z[1]-a[1])*2/3],z])
  f.update(points=pts,segments=segs,polygon=pts,body_path=E.NS['bodypath'](pts,segs))
  # Full collision path uses the actual star; padding failure is reported, never hidden by shrinking.
  f['minimum_padding_pt']=clearance
 return f
def scene(state):
 start=time.perf_counter();result=E.scene(state)
 for b,item in zip(state['balloons'],result['items']):
  if b['expressive']['spans']:
   if len(b['text'].split())>18:
    result['findings'].append({'code':'TEXT_STYLE_BOUNDED_REFLOW','level':'WARNING','objects':[b['id']],'panel':b['panel'],'detail':'Exact styled-run metrics; bounded mechanical wrap search, no global optimum claimed.'})
   else:
    baseline=E.fit(b['text'],b['width_micropt']/1e6,b.get('body_scale_ppm',1000000))
    if item['lines']!=baseline['lines']:result['findings'].append({'code':'TEXT_STYLE_WRAP_CHANGED','level':'WARNING','objects':[b['id']],'panel':b['panel'],'detail':'Exact styled-run metrics changed wrap; emphasis and text size preserved.'})
 result['warnings']=sum(f['level']=='WARNING' for f in result['findings'])
 # Explicit HUMAN soft preset: broken contour, no text or identity styling.
 for b in state['balloons']:
  if b['expressive']['balloon_style']=='WHISPER':
   marker='<g data-balloon="'+b['id']+'"';a=result['svg'].index(marker);z=result['svg'].index('stroke-width=".55"',a);result['svg']=result['svg'][:z]+result['svg'][z:].replace('stroke-width=".55"','stroke-width=".55" stroke-dasharray="2 1.5"',1)
 result['typography']=[{'id':b['id'],'text_hash':text_hash(b['text']),'runs':runs(b['text'],b['expressive']['spans']),'font_family':resolve(state,b,'font_family'),'font_size_micropt':resolve(state,b,'font_size_micropt'),'balloon_style':b['expressive']['balloon_style']} for b in state['balloons']];result['engine_identity']={'schema':'HUMAN_EXPRESSIVE_LETTERING/v0.1-RESEARCH','expressive_sha256':E.sha(__file__),'geometry_adapter_sha256':E.sha(E.__file__),'face_catalog_hash':E.digest(CATALOG),'harfbuzz':E.hb.version_string()};result['timings_ms']={'shape_reflow_body_tail_validation_total':(time.perf_counter()-start)*1000};return result
def mutate(state,q,origin):
 if origin!='HUMAN_UI':raise ValueError('HUMAN_EXPRESSIVE_STYLE_AUTHORITY_REQUIRED')
 before_typography={item['id']:E.digest([resolve(state,item,'font_family'),resolve(state,item,'font_size_micropt'),item['expressive']['spans']]) for item in state['balloons']}
 b=next(b for b in state['balloons'] if b['id']==q['balloon_id']);prior=copy.deepcopy({'expressive':b['expressive'],'overrides':state['expressive_overrides']});op=q['operation']
 if q.get('dialogue_hash')!=text_hash(b['text']):raise ValueError('TEXT_STYLE_SPAN_STALE')
 if op=='SET_TEXT_STYLE':
  if q['style'] not in ('REGULAR','RESET_TO_INHERITED'):face(resolve(state,b,'font_family')[0],q['style'])
  b['expressive']['spans']=normalize(b['text'],b['expressive']['spans'],q['start'],q['end'],q['style'])
 elif op=='SET_BALLOON_STYLE':b['expressive']['balloon_style']=q['style']
 elif op in ('SET_FONT_SIZE','SET_FONT_FAMILY'):
  prop='font_size_micropt' if op=='SET_FONT_SIZE' else 'font_family';scope=q.get('scope','balloon');key=scope+':'+(b['id'] if scope=='balloon' else b['panel']) if scope in ('balloon','panel') else scope
  if scope not in ('balloon','panel','page','project'):raise ValueError('INVALID_SCOPE')
  if q['value'] is None:state['expressive_overrides'][prop].pop(key,None)
  else:state['expressive_overrides'][prop][key]=q['value']
 else:raise ValueError('EXPRESSIVE_OPERATION_UNKNOWN')
 validate(state)
 if op in ('SET_TEXT_STYLE','SET_FONT_SIZE','SET_FONT_FAMILY'):
  for affected in state['balloons']:
   changed=before_typography[affected['id']]!=E.digest([resolve(state,affected,'font_family'),resolve(state,affected,'font_size_micropt'),affected['expressive']['spans']])
   if changed and len(affected['text'].split())>18:
    import sys; from . import bounded_reflow  # Phase 2B: restored (package-relative)
    affected['interactive_reflow']=bounded_reflow.propose(E,sys.modules[__name__],state,affected,affected['width_micropt']/1e6)
 b.setdefault('protected_properties',[])
 if op not in b['protected_properties']:b['protected_properties'].append(op)
 return {'actor':'HUMAN','origin':'LOCAL_BROWSER_UI_NOT_CRYPTOGRAPHIC_HUMAN_IDENTITY','scope':q.get('scope','balloon'),'property':op,'balloon':b['id'],'prior':prior,'new':copy.deepcopy({'expressive':b['expressive'],'overrides':state['expressive_overrides']})}
