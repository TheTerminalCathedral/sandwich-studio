"""Opt-in joint wrap/shape/size fitting; exact local font outlines, no auto shrink."""
import copy,math
from functools import lru_cache
SCHEMA='JOINT_COMPACT_LAYOUT/v1'
SHAPES=('ORGANIC','ELLIPSE','TV')
E=X=None
METRICS={};FITS={};PROPOSALS={}

def fingerprint(state,b):
 return E.digest([b['text'],b['expressive']['spans'],X.resolve(state,b,'font_family')[0],X.resolve(state,b,'font_size_micropt')[0],b.get('body_scale_ppm',1000000)])

def metric(b,family,size,a,z):
 key=E.digest([b['text'],b['expressive']['spans'],family,size,a,z])
 if key not in METRICS:
  if len(METRICS)>4096:METRICS.clear()
  METRICS[key]=X.shape_line(b['text'],b['expressive']['spans'],a,z,family,size)
 return METRICS[key]

def contour(shape,style,w,h):
 if shape=='ORGANIC' and style!='JAGGED':return E.base.projected('LONG_SPEECH','B','0'*64,[0,0,w,h])[:3]
 points=[];n=32;power=.5 if shape=='TV' else 1
 for i in range(n):
  a=-math.pi/2+i*math.tau/n;c,s=math.cos(a),math.sin(a);r=1 if style!='JAGGED' or i%2==0 else .94
  points.append([w/2+math.copysign(abs(c)**power,c)*w/2*r,h/2+math.copysign(abs(s)**power,s)*h/2*r])
 segments=[]
 for i,(a,z) in enumerate(zip(points,points[1:]+points[:1])):
  if style=='JAGGED':segments.append([a,[a[0]+(z[0]-a[0])/3,a[1]+(z[1]-a[1])/3],[a[0]+(z[0]-a[0])*2/3,a[1]+(z[1]-a[1])*2/3],z])
  else:
   p=points[(i-1)%n];q=points[(i+2)%n]
   segments.append([a,[a[0]+(z[0]-p[0])/6,a[1]+(z[1]-p[1])/6],[z[0]-(q[0]-a[0])/6,z[1]-(q[1]-a[1])/6],z])
 poly=[E.base.cubic(*seg,k/2) for seg in segments for k in range(2)] if style!='JAGGED' else points
 return points,segments,poly

def clearance(poly,rects):
 values=[]
 for rect in rects:
  if not all(E.base.pinpoly(p,poly) for p in rect):return -1
  values.extend(E.base.clearance(p,poly) for p in rect)
  left,right=min(p[0] for p in rect),max(p[0] for p in rect);top,bottom=min(p[1] for p in rect),max(p[1] for p in rect)
  for p in poly:
   if left<p[0]<right and top<p[1]<bottom:return -1
   # Distance from contour vertex to the closed rectangular ink bound.
   values.append(math.hypot(max(left-p[0],0,p[0]-right),max(top-p[1],0,p[1]-bottom)))
 return min(values)

def fitted(state,b,width,lines,shape):
 family=X.resolve(state,b,'font_family')[0];size=X.resolve(state,b,'font_size_micropt')[0]/1e6
 for style in {'REGULAR'}|{s['style'] for s in b['expressive']['spans']}:X.face(family,style)
 key=E.digest([fingerprint(state,b),width,lines,shape,b['expressive']['balloon_style']])
 if key in FITS:return copy.deepcopy(FITS[key])
 if ' '.join(lines)!=b['text']:raise ValueError('COMPACT_WRAP_TEXT_MISMATCH')
 ms=[];offset=0
 for line in lines:ms.append(metric(b,family,size,offset,offset+len(line)));offset+=len(line)+1
 if max(m['width'] for m in ms)+2*E.PAD>width:raise ValueError('COMPACT_WIDTH_NO_FIT')
 leading=max(size*1.14,max(m['height'] for m in ms)+2);height_text=(len(ms)-1)*leading+max(m['height'] for m in ms)
 def at(height):
  pts,segs,poly=contour(shape,b['expressive']['balloon_style'],width,height)
  layouts=[{'run':m,'x':(width-m['width'])/2,'y':(height-height_text)/2+i*leading+(max(z['height'] for z in ms)-m['height'])/2} for i,m in enumerate(ms)]
  rects=[E.NS['rectpoly']([l['x'],l['y'],l['run']['width'],l['run']['height']]) for l in layouts]
  return clearance(poly,rects),pts,segs,poly,layouts
 lo=height_text+2*E.PAD;hi=max(lo*1.2,width*.35)
 for _ in range(9):
  E.wrap_search.check_budget()
  if at(hi)[0]>=E.PAD:break
  hi*=1.3
 else:raise ValueError('COMPACT_SHAPE_NO_FIT')
 for _ in range(9):
  E.wrap_search.check_budget();mid=(lo+hi)/2
  if at(mid)[0]>=E.PAD:hi=mid
  else:lo=mid
 height=math.ceil(hi*4)/4*max(1,b.get('body_scale_ppm',1000000)/1e6)
 pad,pts,segs,poly,layouts=at(height)
 if pad<E.PAD:raise ValueError('COMPACT_PADDING_NO_FIT')
 svg=''
 for l in layouts:
  m=l['run'];left,bottom,right,top=m['ink_pt']
  for run in m['runs']:
   for g in run['glyphs']:
    gx=l['x']-left+g['origin_pt'][0];gy=l['y']+top-g['origin_pt'][1]
    svg+=f'<path d="{g["path"]}" transform="translate({gx:.6f} {gy:.6f}) scale({g["scale"]:.9f} {-g["scale"]:.9f})" fill="black"/>'
 result={'width':width,'height':height,'points':pts,'segments':segs,'polygon':poly,'body_path':E.NS['bodypath'](pts,segs),'glyph_svg':svg,'lines':list(lines),'line_layout':layouts,'font_pt':size,'padding_pt':E.PAD,'minimum_padding_pt':pad}
 if len(FITS)>256:FITS.clear()
 FITS[key]=result;return copy.deepcopy(result)

def wraps(state,b,width):
 from .bounded_reflow import candidates  # Phase 2A: package-relative import (only change)
 family=X.resolve(state,b,'font_family')[0];size=X.resolve(state,b,'font_size_micropt')[0]/1e6
 yield from candidates(b['text'],width,E.PAD,lambda a,z:metric(b,family,size,a,z)['width'],E.wrap_search.check_budget)

def install(e,x):
 global E,X
 E=e;X=x;previous=x.fit_balloon
 def fit(state,b,width):
  plan=b.get('compact_layout')
  if not plan:return previous(state,b,width)
  if plan['schema']!=SCHEMA or plan['shape'] not in SHAPES:raise ValueError('STALE_COMPACT_LAYOUT')
  if plan['input_fingerprint']==fingerprint(state,b) and plan['width_micropt']==round(width*1e6):return fitted(state,b,width,plan['lines'],plan['shape'])
  # Explicit later width/typography edit gets new deterministic derived wraps.
  options=[]
  for i,lines in enumerate(wraps(state,b,width)):
   if i>=4:break
   try:options.append(fitted(state,b,width,lines,plan['shape']))
   except ValueError:continue
  if not options:raise ValueError('COMPACT_LAYOUT_REFLOW_NO_FIT')
  return min(options,key=lambda f:(f['height'],f['lines']))
 x.fit_balloon=fit
 previous_scene=x.scene
 def scene(state):
  result=previous_scene(state)
  if any(b.get('compact_layout') for b in state['balloons']):result['engine_identity']['joint_compact_sha256']=e.sha(__file__)
  return result
 x.scene=scene

def preview(state,q,e,x,scene_for,compact):
 b=compact.selected(state,q,x);before=scene_for(state);old=x.fit_balloon(state,b,b['width_micropt']/1e6)
 cachekey=e.digest([state,b['id'],e.sha(__file__),e.sha(compact.__file__),id(x.fit_balloon),id(compact.no_worse)])
 if cachekey in PROPOSALS:return copy.deepcopy(PROPOSALS[cachekey])
 width=old['width'];maximum=min(450.,state['registration']['panels'][b['panel']]['dimensions_pt'][0]-2)
 widths=sorted(set(round(max(15.,min(maximum,width*factor)),4) for factor in (.55,.7,.85,1,1.15,1.35,1.6))|{round(width,4)})
 # A huge authored balloon must not set the lower bound of compaction. Include
 # text-derived widths independently of the user's currently exaggerated width.
 family=x.resolve(state,b,'font_family')[0];size=x.resolve(state,b,'font_size_micropt')[0]/1e6
 advance=metric(b,family,size,0,len(b['text']))['advance']
 widths=sorted(set(widths)|{round(max(15.,min(maximum,advance/rows+2*e.PAD)),4) for rows in (1,2,3,4)})
 widths.sort(key=lambda w:(abs(w-width),w))
 current_shape=b.get('compact_layout',{}).get('shape','TV' if b.get('compact_envelope') else 'ELLIPSE' if b['expressive']['balloon_style']=='JAGGED' else 'ORGANIC')
 shapes=SHAPES if not b['locks'].get('body_scale') else (current_shape,)
 candidates=[];tried=0
 with e.compact_search_budget(seconds=7,partitions=4096):
  for w in widths:
   choices=[]
   if abs(w-width)<.0001:choices.append(tuple(old['lines']))
   for i,lines in enumerate(wraps(state,b,w)):
    if i>=2:break
    if tuple(lines) not in choices:choices.append(tuple(lines))
   for lines in choices:
    for shape in shapes:
     if shape=='ORGANIC' and b['expressive']['balloon_style']=='JAGGED':continue # ellipse is the same radial family
     tried+=1
     target=copy.deepcopy(b);target.pop('compact_envelope',None);target['width_micropt']=round(w*1e6)
     if not b['locks'].get('body_scale'):target['body_scale_ppm']=1000000
     target['compact_layout']={'schema':SCHEMA,'shape':shape,'lines':list(lines),'width_micropt':round(w*1e6),'input_fingerprint':fingerprint(state,target)}
     try:f=x.fit_balloon(state,target,w)
     except ValueError:continue
     area=f['width']*f['height']
     if f['minimum_padding_pt']>=e.PAD and area<old['width']*old['height']-.01:candidates.append((area,abs(w-width),shape,lines,target,f))
  checked=[]
  for _,_,shape,lines,target,f in sorted(candidates,key=lambda c:c[:4])[:6]:
   draft=copy.deepcopy(state);draft['balloons']=[target if v['id']==b['id'] else v for v in draft['balloons']]
   after=scene_for(draft);safe=compact.no_worse(before,after)
   checked.append((not safe,f['width']*f['height'],shape,lines,target,f,after))
  if not checked:return {'status':'NO_IMPROVEMENT','message':'No smaller readable balloon was found in this bounded search. Your draft is unchanged.'}
  _,area,shape,lines,target,f,after=min(checked,key=lambda c:(c[1],c[0],c[2],c[3]))
 bc,ba=compact.burden(before);ac,aa=compact.burden(after)
 changed=[{'finding':str(k),'before_count':bc[k],'after_count':n,'before_area_pt2':ba[k],'after_area_pt2':aa[k]} for k,n in ac.items() if n>bc[k] or aa[k]>ba[k]+.01]
 p={'schema':compact.VERSION,'base_hash':e.digest(state),'balloon_id':b['id'],'width_micropt':target['width_micropt'],'body_scale_ppm':target.get('body_scale_ppm',1000000),'compact_layout':target['compact_layout'],'module_sha256':e.sha(__file__),'engine_identity':after['engine_identity'],
    'before':{'width_pt':old['width'],'height_pt':old['height'],'lines':old['lines']},'after':{'width_pt':f['width'],'height_pt':f['height'],'lines':f['lines']},'area_reduction_percent':100*(1-area/(old['width']*old['height'])),
    'font_size_pt':f['font_pt'],'padding_pt':e.PAD,'minimum_padding_pt':f['minimum_padding_pt'],'search_widths':len(widths),'shape_candidates':list(shapes),'candidates_checked':tried,'fully_checked_candidates':len(checked),'global_optimum_claimed':False,
    'validation_review_required':bool(changed),'changed_findings':changed,'constraints':'JOINT_SHAPE_WIDTH_HEIGHT_WRAP; exact font/size/spans/padding and position/tail refs preserved; bounded search; draft only'}
 result={'status':'PROPOSAL','proposal':p,'proposal_hash':e.digest(p),'scene':after}
 if len(PROPOSALS)>=8:PROPOSALS.pop(next(iter(PROPOSALS)))
 PROPOSALS[cachekey]=result;return copy.deepcopy(result)
