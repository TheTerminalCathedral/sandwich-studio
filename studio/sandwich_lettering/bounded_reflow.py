"""Deterministic bounded line proposals for a HUMAN long-dialogue resize.

Only new explicit resizes use this path; retained snapshots keep their original
wrap algorithm. Every proposed wrap passes the existing exact physical fitter.
"""
import math
VERSION='LONG_DIALOGUE_RESIZE_REFLOW/v1'

def candidates(text,width,pad,measure,check):
    """Bounded mechanical wraps; exact fitter remains authoritative."""
    words=text.split(' ');count=len(words);cap=width*.88-2*pad;edges={i:[] for i in range(count)}
    starts=[];offset=0
    for word in words:starts.append(offset);offset+=len(word)+1
    for i in range(count):
        for j in range(i+1,count+1):
            check();line=' '.join(words[i:j]);w=measure(starts[i],starts[i]+len(line))
            if w<=cap:edges[i].append((j,line,w))
    least=[count+1]*(count+1);least[count]=0
    for i in reversed(range(count)):least[i]=min((1+least[j] for j,_,_ in edges[i]),default=count+1)
    for rows in range(least[0],min(count,least[0]+4)+1):
        beam={0:[((),math.inf,0.,0.)]}
        for row in range(rows):
            nxt={}
            for i,paths in beam.items():
                for j,line,w in edges.get(i,[]):
                    if least[j]>rows-row-1 or count-j<rows-row-1:continue
                    for lines,mn,mx,total in paths:
                        check();nxt.setdefault(j,[]).append((lines+(line,),min(mn,w),max(mx,w),total+w*w))
            beam={j:sorted(items,key=lambda v:(v[2]-v[1],v[3],v[0]))[:16] for j,items in nxt.items()}
        for lines,_,_,_ in beam.get(count,[]):yield lines

def propose(e,x,state,b,width):
    family=x.resolve(state,b,'font_family')[0];size=x.resolve(state,b,'font_size_micropt')[0]/1e6
    if b.get('compact_layout'):
        fit=x.fit_balloon(state,b,width)
        return {'schema':VERSION,'lines':fit['lines'],'text_sha256':x.text_hash(b['text']),
                'width_micropt':round(width*1e6),'font_sha256':x.face(family,'REGULAR')['sha256'],
                'font_pt':size,'body_scale_ppm':b.get('body_scale_ppm',1000000),'global_optimum_claimed':False}
    if b['expressive']['spans'] or family!=x.default_family() or size!=e.SIZE:
        fit=x.styled_fit(b,width,family,size)
        return {'schema':VERSION,'lines':fit['lines'],'text_sha256':x.text_hash(b['text']),
                'width_micropt':round(width*1e6),'font_sha256':x.face(family,'REGULAR')['sha256'],
                'font_pt':size,'body_scale_ppm':b.get('body_scale_ppm',1000000),
                'global_optimum_claimed':False}
    words=b['text'].split(' ');count=len(words);cap=width*.88-2*e.PAD;edges={i:[] for i in range(count)}
    for i in range(count):
        for j in range(i+1,count+1):
            e.wrap_search.check_budget();line=' '.join(words[i:j]);w=e.shaped(line,size)['width']
            if w<=cap:edges[i].append((j,line,w))
    least=[count+1]*(count+1);least[count]=0
    for i in reversed(range(count)):least[i]=min((1+least[j] for j,_,_ in edges[i]),default=count+1)
    tested=0
    for lines_count in range(least[0],min(count,least[0]+4)+1):
        beam={0:[((),math.inf,0.,0.)]}
        for row in range(lines_count):
            nxt={}
            for i,paths in beam.items():
                for j,line,w in edges.get(i,[]):
                    if least[j]>lines_count-row-1 or count-j<lines_count-row-1:continue
                    for lines,mn,mx,variance in paths:
                        e.wrap_search.check_budget()
                        item=(lines+(line,),min(mn,w),max(mx,w),variance+w*w)
                        nxt.setdefault(j,[]).append(item)
            beam={j:sorted(items,key=lambda v:(v[2]-v[1],v[3],v[0]))[:16] for j,items in nxt.items()}
        options=[]
        for lines,mn,mx,_ in beam.get(count,[]):
            e.wrap_search.check_budget();tested+=1
            try:
                fit=e.fit(b['text'],width,b.get('body_scale_ppm',1000000),lines)
            except ValueError:continue
            if fit['minimum_padding_pt']>=e.PAD-.02:options.append(((len(lines),mx-mn,fit['height'],lines),lines))
        if options:
            lines=min(options)[1]
            return {'schema':VERSION,'lines':list(lines),'text_sha256':x.text_hash(b['text']),
                    'width_micropt':round(width*1e6),'font_sha256':e.FONT_BINDING['sha256'],
                    'font_pt':size,'body_scale_ppm':b.get('body_scale_ppm',1000000),
                    'candidates_checked':tested,'beam_per_endpoint':16,'global_optimum_claimed':False}
    raise ValueError('No readable balloon was found at this width in the bounded search. The change was not saved; try a larger width.')
