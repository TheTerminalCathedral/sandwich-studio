# Phase 2B: extracted from the shared lettering editor; only the Node.js resolution changed.
"""Optional draft metadata + shared vector renderer. No migrations or state writer."""
import copy,json,subprocess,functools,xml.etree.ElementTree as ET
from pathlib import Path
HOME=Path(__file__).resolve().parent
NODE=None  # Phase 2B: set by the service to the preflighted Node.js executable (was a fixed system path)
OPS=frozenset(['BRING_TO_FRONT','SEND_TO_BACK','BRING_FORWARD','SEND_BACKWARD','CONNECT_BUBBLES','DISCONNECT_BUBBLES'])
NS='http://www.w3.org/2000/svg'
ET.register_namespace('',NS)
def tag(t):return '{'+NS+'}'+t
def order(s):
 ids=[b['id'] for b in s['balloons']];old=s.get('bubble_layer_order',ids)
 return [q for q in old if q in ids]+[q for q in ids if q not in old]
def validate(s):
 if 'bubble_layer_order' in s:
  q=s['bubble_layer_order']
  if not isinstance(q,list) or any(not isinstance(k,str) for k in q) or len(q)!=len(set(q)):raise ValueError('INVALID_BUBBLE_LAYER_ORDER')
 con=s.get('bubble_connections',{})
 if not isinstance(con,dict):raise ValueError('INVALID_BUBBLE_CONNECTIONS')
 for k,q in con.items():
  if not isinstance(k,str) or not isinstance(q,dict) or type(q.get('enabled')) is not bool or q.get('target_id') is not None and not isinstance(q.get('target_id'),str):raise ValueError('INVALID_BUBBLE_CONNECTION')
def compatible(a,b):
 def style(q):return (q.get('fill','black').lower(),q.get('stroke','none').lower(),q.get('stroke-width','1'),q.get('stroke-dasharray','none'),q.get('opacity','1'))
 return style(a)==style(b) and style(a)[0] in ('white','#fff','#ffffff')
def shape_nodes(sc):
 root=ET.fromstring(sc.get('_unconnected_svg',sc['svg']));groups={q.get('data-balloon'):q for q in root if q.get('data-balloon')}
 return root,groups,{k:list(g)[0] for k,g in groups.items()}
def relationships(s,sc,engine):
 items={q['id']:q for q in sc['items']};bs={q['id']:q for q in s['balloons']};layers=order(s);edges={};warnings=[]
 _,_,paths=shape_nodes(sc)
 # Probe the same exact compound vector paths used for paint/hit testing,
 # including the target's tail. Body-only polygons excluded valid joins.
 probes=[];pairs=[]
 for source in layers:
  if not s.get('bubble_connections',{}).get(source,{}).get('enabled') or source not in items or not items[source].get('tail'):continue
  for target in layers:
   if source==target or target not in items or items[target]['panel']!=items[source]['panel']:continue
   probes.append({'d':paths[target].get('d'),'point':items[source]['tail']['tip']});pairs.append((source,target))
 hits=set(pair for pair,inside in zip(pairs,contains(json.dumps({'operation':'contains','probes':probes},sort_keys=True,separators=(',',':'))) if probes else []) if inside)
 for id in layers:
  config=s.get('bubble_connections',{}).get(id,{})
  if not config.get('enabled') or id not in items:continue
  own=items[id];candidates=[]
  for target in reversed(layers):
   if target==id or target not in items or items[target]['panel']!=own['panel']:continue
   if (id,target) in hits:candidates.append(target)
  preferred=config.get('target_id')
  if preferred in candidates:candidates.remove(preferred);candidates.insert(0,preferred)
  for target in candidates:
   if not compatible(paths[id].attrib,paths[target].attrib):
    warnings.append({'code':'CONNECTION_PAINT_INCOMPATIBLE','objects':[id,target]});continue
   trail={id};p=target
   while p in edges and p not in trail:trail.add(p);p=edges[p]
   if p in trail or target==id:
    warnings.append({'code':'CONNECTION_CYCLE_REJECTED','objects':[id,target]});continue
   edges[id]=target;break
  if preferred and preferred not in bs:warnings.append({'code':'CONNECTION_TARGET_UNAVAILABLE','objects':[id,preferred]})
 return edges,warnings
@functools.lru_cache(maxsize=256)
def contains(canonical):
 if not NODE:raise RuntimeError('NODE_REQUIRED_FOR_CONNECTED_BALLOONS')
 result=subprocess.run([NODE,str(HOME/'union.cjs')],input=canonical,encoding='utf8',capture_output=True,timeout=8,check=True,cwd=str(HOME))
 return tuple(json.loads(result.stdout)['inside'])
@functools.lru_cache(maxsize=256)
def union(canonical):
 if not NODE:raise RuntimeError('NODE_REQUIRED_FOR_CONNECTED_BALLOONS')
 result=subprocess.run([NODE,str(HOME/'union.cjs')],input=canonical,encoding='utf8',capture_output=True,timeout=8,check=True,cwd=str(HOME))
 return json.loads(result.stdout)['d']
def components(edges):
 out=[]
 for a,b in edges.items():
  group={a,b};touch=[s for s in out if s&group]
  for s in touch:group|=s;out.remove(s)
  out.append(group)
 return out
def render(s,sc,e):
 validate(s);layers=order(s);edges,warnings=relationships(s,sc,e)
 root,groups,paths=shape_nodes(sc);items={i['id']:i for i in sc['items']}
 sc['_unconnected_svg']=sc['svg']
 metadata={'version':'BUBBLE_LAYERS_CONNECTIONS/v1.0-RESEARCH','supported':True,'order':layers,'connections':edges,'warnings':warnings,
 'hit_shapes':{id:{'d':paths[id].get('d'),'xy':s['registration']['panels'][items[id]['panel']]['origin_bleed_pt']} for id in layers}}
 sc['bubble_features']=metadata
 # Preserve old SVG bytes/appearance exactly unless explicitly authored feature metadata exists.
 if 'bubble_layer_order' not in s and not s.get('bubble_connections'):return sc
 groupsets=components(edges);membership={id:q for q in groupsets for id in q};done=set();children=[]
 for id in layers:
  if id in done:continue
  group=membership.get(id)
  if not group:children.append(copy.deepcopy(groups[id]));done.add(id);continue
  # A seamless connected form is one paint unit, at its frontmost member's rank.
  if id!=max(group,key=layers.index):continue
  members=[x for x in layers if x in group];payload=[]
  for m in sorted(members):
   p=paths[m];payload.append({'d':p.get('d'),'xy':s['registration']['panels'][items[m]['panel']]['origin_bleed_pt']})
  joined=union(json.dumps(payload,sort_keys=True,separators=(',',':')))
  paint={k:v for k,v in paths[id].attrib.items() if k!='d'}
  outer=ET.Element(tag('g'),{'data-connected-bubbles':' '.join(members)})
  ET.SubElement(outer,tag('path'),dict(paint,d=joined))
  children.append(outer)
  for m in members:
   glyph=copy.deepcopy(groups[m]);glyph.remove(list(glyph)[0]);children.append(glyph);done.add(m)
 # Keep unrelated SVG defs/metadata, replace only existing bubble groups.
 old=list(root);insert=min((old.index(g) for g in groups.values()),default=len(old))
 for g in groups.values():root.remove(g)
 for n,q in enumerate(children):root.insert(insert+n,q)
 sc['svg']=ET.tostring(root,encoding='unicode')
 joinedpairs={frozenset((a,b)) for comp in groupsets for a in comp for b in comp if a!=b}
 filtered=[]
 for q in sc['findings']:
  if q['code'] in ('TAIL_BALLOON_COLLISION','BALLOON_COLLISION') and frozenset(q['objects']) in joinedpairs:
   # Explicitly connected shapes intentionally overlap; text overlap remains separately checked.
   continue
  filtered.append(q)
 sc['findings']=filtered
 # Joining outlines never licenses overlapping text. Keep independent text geometries.
 def text_boxes(item):
  ox,oy=item['bbox_pt'][:2];out=[]
  for line in item.get('glyph_layout',[]):
   run=line.get('run',{});w=run.get('width',0);h=run.get('height',0)
   if w and h:out.append([ox+line['x'],oy+line['y'],w,h])
  return out
 for comp in groupsets:
  seq=sorted(comp)
  for i,a in enumerate(seq):
   for b in seq[i+1:]:
    if any(e.overlap(q,r)>.01 for q in text_boxes(items[a]) for r in text_boxes(items[b])):
     sc['findings'].append({'code':'CONNECTED_TEXT_OVERLAP','level':'HARD_INVALID','objects':[a,b],'panel':items[a]['panel'],'detail':'Independent text bounds overlap; move/resize without changing dialogue.','witness_pt':None})
 for warning in warnings:sc['findings'].append(dict(warning,level='WARNING',panel=items[warning['objects'][0]]['panel'],detail='Connection kept separate; geometry/paint/cycle boundary.',witness_pt=None))
 sc['hard_findings']=sum(q['level']=='HARD_INVALID' for q in sc['findings']);sc['warnings']=sum(q['level']=='WARNING' for q in sc['findings'])
 sc['status']='NEEDS_HELP' if sc['hard_findings'] else 'READY_FOR_HUMAN_REVIEW_WITH_PROVISIONAL_REGIONS'
 return sc
def refresh(s,sc,e):
 if not s.get('bubble_connections'):return
 edges,_=relationships(s,sc,e)
 for id,q in s['bubble_connections'].items():q['target_id']=edges.get(id) if q['enabled'] else None
def mutate(s,q,sc,e,origin):
 if origin!='HUMAN_UI':raise ValueError('HUMAN_BUBBLE_LAYER_CONNECTION_AUTHORITY_REQUIRED')
 id=q['balloon_id'];b=next(b for b in s['balloons'] if b['id']==id);op=q['operation']
 if op in ('CONNECT_BUBBLES','DISCONNECT_BUBBLES'):
  s.setdefault('bubble_connections',{})[id]={'enabled':op=='CONNECT_BUBBLES','target_id':None}
  refresh(s,sc,e);prop='connection'
 else:
  seq=order(s);i=seq.index(id);seq.remove(id)
  j={'BRING_TO_FRONT':len(seq),'SEND_TO_BACK':0,'BRING_FORWARD':min(len(seq),i+1),'SEND_BACKWARD':max(0,i-1)}[op]
  seq.insert(j,id);s['bubble_layer_order']=seq;prop='stacking_order'
 b['protected_properties']=sorted(set(b.get('protected_properties',[])+[prop]))
 return {'actor':'HUMAN','origin':'LOCAL_BROWSER_UI_NOT_CRYPTOGRAPHIC_PHYSICAL_PERSON_PROOF','property':prop,'balloon':id,'operation':op}
def install(e,x):
 old_validate=e.validate_state;old_scene=x.scene
 def check(s):old_validate(s);validate(s)
 def scene(s):return render(s,old_scene(s),e)
 e.validate_state=check;x.scene=scene
