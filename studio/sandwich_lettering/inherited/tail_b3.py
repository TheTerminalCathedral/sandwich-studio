"""Inherited lettering geometry, copied verbatim from the original research implementation.

Definitions are executed into an explicit namespace by sandwich_lettering.engine
(the same mechanism the original editor used); this module is not imported directly.
"""

# --- inherited definitions (verbatim) ---
def split(seg,t):
 def lerp(a,b):return [(1-t)*a[k]+t*b[k] for k in (0,1)]
 a,b,c=lerp(seg[0],seg[1]),lerp(seg[1],seg[2]),lerp(seg[2],seg[3]);d,f=lerp(a,b),lerp(b,c);g=lerp(d,f)
 return [seg[0],a,d,g],[g,f,c,seg[3]]

# --- inherited definitions (verbatim) ---
def tail(e,points,segs):
 tip=e['tip'];idx=min(range(16),key=lambda i:math.dist(base.cubic(*segs[i],.5),tip));start=base.cubic(*segs[idx],.5)
 c1=[start[k]+(tip[k]-start[k])*.45 for k in (0,1)];dist=math.dist(e['anchor'],tip);handle=math.dist(start,tip)*.32
 c2=[tip[k]-(e['anchor'][k]-tip[k])*handle/dist for k in (0,1)]
 # amendment (issue #68, not verbatim): the final tangent aims at the speaker anchor; when that turns more than 45 degrees
 # away from the approach (start->tip) the curve overshoots and hooks back at the tip, so the turn is limited to 45 degrees.
 # Tails turning 45 degrees or less are bit-identical to the inherited definition.
 approach=math.atan2(tip[1]-start[1],tip[0]-start[0]);turn=(math.atan2(e['anchor'][1]-tip[1],e['anchor'][0]-tip[0])-approach+math.pi)%(2*math.pi)-math.pi
 if abs(turn)>math.pi/4:aim=approach+math.copysign(math.pi/4,turn);c2=[tip[0]-math.cos(aim)*handle,tip[1]-math.sin(aim)*handle]
 a=base.cubic(*segs[idx],.19);b=base.cubic(*segs[idx],.81);u=[(b[k]-a[k])*.5 for k in (0,1)]
 first=[a,[c1[k]-u[k]*.45 for k in (0,1)],[c2[k]-u[k]*.08 for k in (0,1)],tip];second=[tip,[c2[k]+u[k]*.08 for k in (0,1)],[c1[k]+u[k]*.45 for k in (0,1)],b]
 route=[base.cubic(start,c1,c2,tip,t/64) for t in range(65)];length=sum(math.dist(a,b) for a,b in zip(route,route[1:]));poly=[base.cubic(*s,t/64) for s in (first,second) for t in range(65)]
 path='M '+','.join(base.num(v) for v in points[0]);commands=[]
 for j,s in enumerate(segs):
  if j==idx:commands.extend([base.cpath(old.split(s,.19)[0]),base.cpath(first),base.cpath(second),base.cpath(old.split(s,.81)[1])])
  else:commands.append(base.cpath(s))
 return path+' '+' '.join(commands)+' Z',route,poly,length
