"""Inherited lettering geometry, copied verbatim from the original research implementation.

Definitions are executed into an explicit namespace by sandwich_lettering.engine
(the same mechanism the original editor used); this module is not imported directly.
"""

# --- inherited definitions (verbatim) ---
def inside(p,b):return b[0]<=p[0]<=b[0]+b[2] and b[1]<=p[1]<=b[1]+b[3]
def distseg(p,a,b):
 dx=b[0]-a[0];dy=b[1]-a[1];t=max(0,min(1,((p[0]-a[0])*dx+(p[1]-a[1])*dy)/(dx*dx+dy*dy or 1)))
 return math.hypot(p[0]-a[0]-t*dx,p[1]-a[1]-t*dy)
def pinpoly(p,poly):
 v=False;x,y=p
 for a,b in zip(poly,poly[1:]+poly[:1]):
  if (a[1]>y)!=(b[1]>y) and x<(b[0]-a[0])*(y-a[1])/(b[1]-a[1])+a[0]:v=not v
 return v
def clearance(p,poly):return min(distseg(p,a,b) for a,b in zip(poly,poly[1:]+poly[:1]))
def cubic(a,b,c,d,t):return [(1-t)**3*a[k]+3*(1-t)**2*t*b[k]+3*(1-t)*t*t*c[k]+t**3*d[k] for k in (0,1)]
KNOTS=[(0,-1),(.40,-.95),(.73,-.74),(.94,-.40),(1,0),(.94,.39),(.71,.75),(.38,.95),(0,1),(-.39,.94),(-.74,.71),(-.96,.36),(-1,0),(-.95,-.39),(-.71,-.73),(-.38,-.94)]
FAMILIES={
 'SHORT_REPLY':dict(aspect=[1.5,4.0],asym=[.025,-.02,.012,.02]),
 'MEDIUM_SPEECH':dict(aspect=[1.8,4.0],asym=[-.018,.026,.015,-.015]),
 'WIDE_SPEECH':dict(aspect=[2.0,5.5],asym=[.025,.015,-.02,.012]),
 'LONG_SPEECH':dict(aspect=[1.2,3.8],asym=[-.024,.02,.022,-.012])}
def knots(family,variant,seed):
 if variant=='A':return [(math.sin(i*math.pi/8),-math.cos(i*math.pi/8)) for i in range(16)],0
 a=FAMILIES[family]['asym'];out=[];maximum=0
 for i,(x,y) in enumerate(KNOTS):
  if family=='LONG_SPEECH':x=math.copysign(abs(x)**.60,x);y=math.copysign(abs(y)**.60,y)
  t=i*math.pi/8;rad=1+a[0]*math.cos(2*t)+a[1]*math.sin(2*t)+a[2]*math.cos(3*t)+a[3]*math.sin(3*t)
  delta=0
  if variant=='C':
   phase1=int(seed[:8],16)/2**32*2*math.pi;phase2=int(seed[8:16],16)/2**32*2*math.pi
   delta=CFG['max_deformation']*(.6*math.sin(2*t+phase1)+.4*math.sin(3*t+phase2));maximum=max(maximum,abs(delta))
  out.append((x*(rad+delta),y*(rad+delta)))
 return out,maximum
def bodysegments(points):
 seg=[];n=len(points)
 for i in range(n):
  p0,p1,p2,p3=[points[k%n] for k in (i-1,i,i+1,i+2)]
  c1=[p1[k]+(p2[k]-p0[k])/6 for k in (0,1)];c2=[p2[k]-(p3[k]-p1[k])/6 for k in (0,1)]
  seg.append([p1,c1,c2,p2])
 return seg
def projected(family,variant,seed,b):
 qs,amp=knots(family,variant,seed);x,y,w,h=b
 points=[[x+w/2+q[0]*w*.46,y+h/2+q[1]*h*.46] for q in qs]
 if variant=='A':
  # Exact mathematical ellipse, four cubic arc approximations rendered as native SVG ellipse below.
  points=[[x+w/2+q[0]*w*.46,y+h/2+q[1]*h*.46] for q in qs]
 seg=bodysegments(points);poly=[cubic(*s,j/32) for s in seg for j in range(32)]
 if variant=='A':poly=[[x+w/2+math.sin(j*math.pi/256)*w*.46,y+h/2-math.cos(j*math.pi/256)*h*.46] for j in range(512)]
 return points,seg,poly,amp
def num(v):return f'{v:.4f}'
def cpath(s):return 'C '+' '.join(num(v) for p in s[1:] for v in p)
