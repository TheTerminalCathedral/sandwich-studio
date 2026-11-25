"""Inherited lettering geometry, copied verbatim from the original research implementation.

Definitions are executed into an explicit namespace by sandwich_lettering.engine
(the same mechanism the original editor used); this module is not imported directly.
"""

# --- inherited definitions (verbatim) ---
def organic_segments(pts,segs,settings,seed):
 strength=settings['strength_permille']/1000 if settings['preset']=='SUBTLE_OUTLINE' else 0
 if not strength:return pts,segs,[base.cubic(*seg,i/32)for seg in segs for i in range(32)]
 raw=hashlib.sha256(seed.encode()).digest();off=[]
 for i,p in enumerate(pts):
  tangent=[segs[i][1][k]-segs[(i-1)%16][2][k] for k in (0,1)];length=math.hypot(*tangent)or 1
  amplitude=(raw[i]/255*2-1)*.22*strength;off.append([-tangent[1]/length*amplitude,tangent[0]/length*amplitude])
 varied=[]
 for i,seg in enumerate(segs):
  j=(i+1)%16;varied.append([[p[k]+off[i if n<2 else j][k]for k in (0,1)]for n,p in enumerate(seg)])
 points=[s[0]for s in varied];poly=[base.cubic(*seg,i/32)for seg in varied for i in range(32)]
 return points,varied,poly
def shaped(text,size=SIZE):
 key=(active_font_id,text,size)
 if key in _cache:return _cache[key]
 if any(ord(ch) not in cmap for ch in text):raise ValueError('FONT_MISSING_GLYPH')
 b=hb.Buffer();b.add_str(text);b.guess_segment_properties();hb.shape(hf,b,{'kern':True,'liga':True});runs=[];boxes=[];cursor=0
 for i,p in zip(b.glyph_infos,b.glyph_positions):
  if not i.codepoint:raise ValueError('FONT_MISSING_GLYPH')
  name=order[i.codepoint];pen=SVGPathPen(glyphs);glyphs[name].draw(pen);bp=BoundsPen(glyphs);glyphs[name].draw(bp);origin=[cursor+p.x_offset,p.y_offset]
  if bp.bounds:boxes.append([origin[0]+bp.bounds[0],origin[1]+bp.bounds[1],origin[0]+bp.bounds[2],origin[1]+bp.bounds[3]])
  runs.append({'gid':i.codepoint,'cluster':i.cluster,'advance':p.x_advance,'origin_fu':origin,'path':pen.getCommands()});cursor+=p.x_advance
 box=[min(x[0] for x in boxes),min(x[1] for x in boxes),max(x[2] for x in boxes),max(x[3] for x in boxes)] if boxes else [0,0,0,0]
 v={'text':text,'glyphs':runs,'ink_fu':box,'width':(box[2]-box[0])*size/up,'height':(box[3]-box[1])*size/up,'advance':cursor*size/up,'font_pt':size};_cache[key]=v;return v
def n(x):return f'{x:.6f}'
def bodypath(points,segs):return 'M '+','.join(n(v) for v in points[0])+' '+' '.join(base.cpath(s) for s in segs)+' Z'
def rectpoly(r):x,y,w,h=r;return [[x,y],[x+w,y],[x+w,y+h],[x,y+h]]
def reference_fit(text,width=None,family='SHORT_REPLY',size=SIZE,organic=None,seed='B1',preferred_height=None,fixed_lines=None):
 organic=organic or INITIAL['test_controls']['organic']
 words=text.split(' ');full=shaped(text,size);width=width or max(50,((max(shaped(t,size)['width']for t in fixed_lines) if fixed_lines else full['width'])+PAD*2)/.65)
 if width<2*PAD+1:raise ValueError('FONT_REDUCTION_POLICY_REQUIRED')
 alternatives=[]
 for cuts in itertools.product((False,True),repeat=max(0,len(words)-1)):
  lines=[];line=words[0]
  for word,cut in zip(words[1:],cuts):
   if cut:lines.append(line);line=word
   else:line+=' '+word
  lines.append(line)
  if fixed_lines is not None and lines!=fixed_lines:continue
  ms=[shaped(x,size) for x in lines]
  if max(m['width'] for m in ms)+2*PAD>width*.88:continue
  leading=max(size*PROFILE['leading_em'],max(m['height'] for m in ms)+2);th=(len(ms)-1)*leading+max(m['height'] for m in ms)
  bw=width
  for factor in (1,1.08,1.18,1.30,1.45,1.65):
   amin,amax=base.FAMILIES[family]['aspect'];bh=max((th+2*PAD)/.92*factor,bw/amax,preferred_height or 0)
   if bw/bh<amin:continue
   pts,segs,poly,_=base.projected(family,'B','0'*64,[0,0,bw,bh]);pts,segs,poly=organic_segments(pts,segs,organic,seed);layouts=[]
   for idx,m in enumerate(ms):
    x=(bw-m['width'])/2;y=(bh-th)/2+idx*leading+(max(z['height'] for z in ms)-m['height'])/2
    if not all(base.pinpoly(v,poly) for v in rectpoly([x-PAD,y-PAD,m['width']+2*PAD,m['height']+2*PAD])):break
    layouts.append({'run':m,'x':x,'y':y})
   if len(layouts)==len(ms) and min(base.clearance(v,poly)for l in layouts for v in rectpoly([l['x'],l['y'],l['run']['width'],l['run']['height']]))>=PAD-.02:
    alternatives.append((len(lines),max(m['width']for m in ms)-min(m['width']for m in ms),bh,lines,pts,segs,poly,layouts));break
 if not alternatives:raise ValueError('FONT_REDUCTION_POLICY_REQUIRED')
 _,_,height,lines,pts,segs,poly,ls=min(alternatives,key=lambda a:(a[0],a[1],a[2],tuple(a[3])))
 g=''
 for l in ls:
  m=l['run'];bx,by,_,top=m['ink_fu'];g+=f'<g transform="translate({n(l["x"]-bx*size/up)},{n(l["y"]+top*size/up)}) scale({n(size/up)},-{n(size/up)})">'
  for q in m['glyphs']:g+=f'<path transform="translate({q["origin_fu"][0]},{q["origin_fu"][1]})" d="{q["path"]}" fill="black"/>'
  g+='</g>'
 return {'width':width,'height':height,'points':pts,'segments':segs,'polygon':poly,'body_path':bodypath(pts,segs),'glyph_svg':g,'lines':lines,'line_layout':ls,'font_pt':size,'padding_pt':PAD,'minimum_padding_pt':min(base.clearance(v,poly)for l in ls for v in rectpoly([l['x'],l['y'],l['run']['width'],l['run']['height']]))}
def fit(text,width=None,family='SHORT_REPLY',size=SIZE,organic=None,seed='B1',body_scale_ppm=1000000,fixed_lines=None,allow_wrap=False):
 if type(body_scale_ppm)is not int or not 900000<=body_scale_ppm<=1200000:raise ValueError('BODY_SCALE_OUT_OF_ENVELOPE')
 if fixed_lines is not None and (not isinstance(fixed_lines,list) or not all(type(t)is str for t in fixed_lines) or ' '.join(fixed_lines)!=text):raise ValueError('EXACT_WRAP_BINDING_MISMATCH')
 reference=reference_fit(text,width,family,size,organic,seed,fixed_lines=fixed_lines)
 q=body_scale_ppm/1e6;target=[reference['width'] if width else reference['width']*q,reference['height']*q];f=reference;limits=[];blockers=[]
 if q!=1:
  try:f=reference_fit(text,target[0],family,size,organic,seed,preferred_height=target[1],fixed_lines=reference['lines'])
  except ValueError:
   try:alternative=reference_fit(text,target[0],family,size,organic,seed,preferred_height=target[1])
   except ValueError:alternative=None
   if alternative and alternative['lines']!=reference['lines']:
    if allow_wrap:f=alternative
    else:blockers.append('WRAP_CHANGE_REQUIRES_AUTHORITY');limits.append('PRESERVED_WRAP')
   else:limits.append('PADDING_OR_FAMILY_FIT');blockers.append('NO_LEGAL_BODY_FIT')
 if width and q!=1:limits.append('EXPLICIT_WIDTH')
 realized=[f['width'],f['height']];constrained=any(abs(a-b)>.00001 for a,b in zip(target,realized))
 if constrained and not limits:limits.append('PADDING_OR_FAMILY_ASPECT')
 f=copy.deepcopy(f);f['body_scale_receipt']={'policy':BODY_POLICY['version'],'resolved_ppm':body_scale_ppm,'reference_fit_hash':digest(reference),'reference_envelope_pt':[reference['width'],reference['height']],'requested_envelope_pt':target,'unconstrained_request_pt':[reference['width']*q,reference['height']*q],'realized_envelope_pt':realized,'width_policy':'EXPLICIT' if width else 'AUTO','wrap_identity':digest(f['lines']),'reference_wrap_identity':digest(reference['lines']),'constrained':constrained,'limiting_constraints':limits,'blockers':blockers,'font_pt':size,'padding_pt':PAD,'stroke_pt':PROFILE['stroke_pt'],'font_reduced':False,'position_anchor':'KEEP_ORIGIN','tail_dependency_result':{'rebuilt':False,'status':'UNPLACED'}}
 return f
