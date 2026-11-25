"""Exact lazy line-count search replacing exhaustive 2**(word_count-1) cuts.

Preserves reference_fit's lexicographic objective: line count first. Every
width-feasible partition at the first geometrically valid line count is tested.
No beam/budget, text change, metric approximation or font reduction here.
"""
import ast,time,contextvars
from contextlib import contextmanager

_search_limit=contextvars.ContextVar('compact_wrap_search_limit',default=None)

class CompactSearchLimit(RuntimeError):
    pass

@contextmanager
def search_budget(seconds=2,partitions=512,reason='COMPACT_SEARCH_BUDGET_REACHED'):
    token=_search_limit.set({'deadline':time.perf_counter()+seconds,'remaining':partitions,'reason':reason})
    try:yield
    finally:_search_limit.reset(token)

def check_budget(partition=False):
    budget=_search_limit.get()
    if budget is None:return
    if partition:budget['remaining']-=1
    if time.perf_counter()>budget['deadline'] or budget['remaining']<0:
        raise CompactSearchLimit(budget['reason'])

def install(engine):
    ns=engine.NS
    engine.compact_search_budget=search_budget
    def wrap_candidates(text,size,width):
        words=text.split(' ');n=len(words);cap=width*.88-2*engine.PAD
        valid={i:[] for i in range(n)}
        for i in range(n):
            check_budget()
            for j in range(i+1,n+1):
                check_budget()
                if ns['shaped'](' '.join(words[i:j]),size)['width']<=cap:
                    valid[i].append(j)
        least=[n+1]*(n+1);least[n]=0
        for i in reversed(range(n)):
            least[i]=min((1+least[j] for j in valid[i]),default=n+1)
        def partitions(i,left,ends):
            check_budget()
            if left==0:
                if i==n:
                    check_budget(partition=True)
                    edges=set(ends[:-1]);yield tuple(k in edges for k in range(1,n))
                return
            if n-i<left or least[i]>left:return
            for j in valid.get(i,[]):
                if n-j>=left-1 and least[j]<=left-1:
                    yield from partitions(j,left-1,ends+[j])
        for count in range(least[0],n+1):yield from partitions(0,count,[])
    def fixed_or_candidates(text,size,width,fixed_lines):
        check_budget()
        if fixed_lines is None:
            yield from wrap_candidates(text,size,width)
            return
        # Body-scale refits already own exact line breaks. Enumerating every
        # possible wrap and filtering for that one schedule is exponential and
        # unnecessary. This emits the identical one cuts tuple directly.
        if not fixed_lines or ' '.join(fixed_lines)!=text:return
        count=len(text.split(' '));ends=[];cursor=0
        for line in fixed_lines[:-1]:
            cursor+=len(line.split(' '));ends.append(cursor)
        check_budget(partition=True)
        yield tuple(i in ends for i in range(1,count))
    ns['wrap_candidates']=wrap_candidates
    ns['fixed_or_candidates']=fixed_or_candidates
    source=engine.WORKER.read_text(encoding='utf-8-sig')
    tree=ast.parse(source);node=next(q for q in tree.body if isinstance(q,ast.FunctionDef) and q.name=='reference_fit')
    class Rewrite(ast.NodeTransformer):
        def visit_For(self,q):
            self.generic_visit(q)
            if isinstance(q.target,ast.Name) and q.target.id=='cuts':
                q.iter=ast.parse('fixed_or_candidates(text,size,width,fixed_lines)',mode='eval').body
                q.body.insert(0,ast.parse('if alternatives and sum(cuts)+1 > alternatives[0][0]:\n break').body[0])
            return q
    node=Rewrite().visit(node);ast.fix_missing_locations(node)
    exec(compile(ast.Module(body=[node],type_ignores=[]),'sandwich_exact_lazy_wrap_search','exec'),ns)
    engine.fit.cache_clear()
    return {'algorithm':'EXACT_LAZY_LINE_COUNT_PARTITIONS','objective_unchanged':True,'approximation':False}
