"""Opt-in text-fitted TV-shaped shout. Saved legacy geometry stays unchanged."""
import copy,math
PROFILE={'schema':'COMPACT_SHOUT_ENVELOPE/v1','base':'SUPERELLIPSE','exponent':4,'vertices':32,'inner_radius':.94}

def polygon(w,h):
 pts=[]
 for i in range(32):
  a=-math.pi/2+i*math.tau/32;r=1 if i%2==0 else .94
  c,s=math.cos(a),math.sin(a)
  pts.append([w/2+math.copysign(abs(c)**.5,c)*w/2*r,h/2+math.copysign(abs(s)**.5,s)*h/2*r])
 return pts

def fit(e,f):
 """Preserve exact wraps and glyphs; minimize height on a bounded physical grid."""
 f=copy.deepcopy(f);w,old_h=f['width'],f['height'];ls=f['line_layout']
 top=min(l['y'] for l in ls);bottom=max(l['y']+l['run']['height'] for l in ls)
 def measure(h):
  shift=(h-old_h)/2;poly=polygon(w,h)
  rects=[e.NS['rectpoly']([l['x'],l['y']+shift,l['run']['width'],l['run']['height']]) for l in ls]
  if any(not e.base.pinpoly(p,poly) for rect in rects for p in rect):return -1
  distances=[e.base.clearance(p,poly) for rect in rects for p in rect]
  for rect in rects:
   xs=[p[0] for p in rect];ys=[p[1] for p in rect]
   for p in poly:
    if min(xs)<p[0]<max(xs) and min(ys)<p[1]<max(ys):return -1
    distances.extend(e.base.distseg(p,a,z) for a,z in zip(rect,rect[1:]+rect[:1]))
  return min(distances)
 lo=max(bottom-top+2*e.PAD,.25);hi=old_h
 if measure(hi)<e.PAD:return None
 # 12 bisections, then round UP to quarter-point; final exact check.
 for _ in range(12):
  e.wrap_search.check_budget();mid=(lo+hi)/2
  if measure(mid)>=e.PAD:hi=mid
  else:lo=mid
 h=min(old_h,math.ceil(hi*4)/4);clearance=measure(h)
 if clearance<e.PAD or h>=old_h-.01:return None
 shift=(h-old_h)/2;pts=polygon(w,h);segs=[]
 for a,z in zip(pts,pts[1:]+pts[:1]):segs.append([a,[a[0]+(z[0]-a[0])/3,a[1]+(z[1]-a[1])/3],[a[0]+(z[0]-a[0])*2/3,a[1]+(z[1]-a[1])*2/3],z])
 for l in ls:l['y']+=shift
 f.update(height=h,points=pts,segments=segs,polygon=pts,body_path=e.NS['bodypath'](pts,segs),minimum_padding_pt=clearance)
 f['glyph_svg']=f'<g transform="translate(0 {shift})">'+f['glyph_svg']+'</g>'
 return f

def install(e,x):
 original=x.fit_balloon
 def fitted(state,b,width):
  f=original(state,b,width)
  if not b.get('compact_envelope'):return f
  if b['compact_envelope']!=PROFILE or b['expressive']['balloon_style']!='JAGGED':raise ValueError('STALE_COMPACT_ENVELOPE')
  result=fit(e,f)
  # A later typography edit may use the full legacy height when no further
  # compaction fits; always retain the explicit TV contour and exact padding.
  if result is None:
   pts=polygon(f['width'],f['height'])
   rects=[e.NS['rectpoly']([l['x'],l['y'],l['run']['width'],l['run']['height']]) for l in f['line_layout']]
   if not all(e.base.pinpoly(p,pts) and e.base.clearance(p,pts)>=e.PAD for rect in rects for p in rect):raise ValueError('COMPACT_ENVELOPE_NO_FIT')
   segs=[[a,[a[0]+(z[0]-a[0])/3,a[1]+(z[1]-a[1])/3],[a[0]+(z[0]-a[0])*2/3,a[1]+(z[1]-a[1])*2/3],z] for a,z in zip(pts,pts[1:]+pts[:1])]
   f.update(points=pts,segments=segs,polygon=pts,body_path=e.NS['bodypath'](pts,segs),minimum_padding_pt=min(e.base.clearance(p,pts) for rect in rects for p in rect));return f
  return result
 x.fit_balloon=fitted

def preview(state,q,e,x,scene_for,compact):
 b=compact.selected(state,q,x)
 if b['locks'].get('body_scale') or b['locks'].get('full'):raise ValueError('COMPONENT_LOCKED')
 before=scene_for(state);old=x.fit_balloon(state,b,b['width_micropt']/1e6)
 if b.get('compact_envelope'):return {'status':'NO_IMPROVEMENT','message':'This balloon already uses the tight shout shape. Change the width to get different line breaks.'}
 draft=copy.deepcopy(state);target=next(v for v in draft['balloons'] if v['id']==b['id']);target['compact_envelope']=dict(PROFILE)
 after=scene_for(draft);new=x.fit_balloon(draft,target,b['width_micropt']/1e6)
 if new['height']>=old['height']-.01:return {'status':'NO_IMPROVEMENT','message':'No smaller shape was found with the same text and padding. Your draft is unchanged.'}
 bc,ba=compact.burden(before);ac,aa=compact.burden(after)
 changed=[{'finding':str(k),'before_count':bc[k],'after_count':n,'before_area_pt2':ba[k],'after_area_pt2':aa[k]} for k,n in ac.items() if n>bc[k] or aa[k]>ba[k]+.01]
 p={'schema':compact.VERSION,'base_hash':e.digest(state),'balloon_id':b['id'],'width_micropt':b['width_micropt'],'module_sha256':e.sha(__file__),
    'engine_identity':after['engine_identity'],'compact_envelope':dict(PROFILE),
    'before':{'width_pt':old['width'],'height_pt':old['height'],'lines':old['lines']},'after':{'width_pt':new['width'],'height_pt':new['height'],'lines':new['lines']},
    'area_reduction_percent':100*(1-new['height']/old['height']),'padding_pt':e.PAD,'minimum_padding_pt':new['minimum_padding_pt'],'font_size_pt':new['font_pt'],
    'validation_review_required':bool(changed),'changed_findings':changed,
    'constraints':'EXPLICIT_TV_SHOUT_ENVELOPE; same width, wraps, font, padding, origin and manual tail references; derived tails revalidate; findings retained; draft only, not acceptance'}
 return {'status':'PROPOSAL','proposal':p,'proposal_hash':e.digest(p),'scene':after}
