"""Read only actual final linked MIR and actual emitted CLR IL. No program execution.
This is a conservative syntactic/CFG screen, never an optimization proof or runtime measure."""
import collections as C, hashlib, json, pathlib as P, re, subprocess, sys
root=P.Path(sys.argv[1]); reader=P.Path(sys.argv[2]); out=P.Path(sys.argv[3]);out.mkdir()
expect={
 'gharchive-full-hour-ranking':('cd109389851a16497736ef226c2ea1d9aa3b63dd9a87a7b964d026952fa31344','687fc9c6a666ecb3d29e239d215109fc96f4eb00b54000db31e0aafcdda7fa23'),
 'flight-route-aggregation':('a8eafb8801054a2d8b95cd4a46de0fdb667f444b84636e3f80051e87927851c4','9e1a1bcce2e48418aa7a9e0c84e7c1b2892a6ebac4fecc8d63b5d43e0b1cd893'),
 'binaryornot-full-wheel-classification':('078b806111e4281a270f14c98a51c1f25c49569f1a99dadfb066b0b453d04612','7f408386a36b8c8924595c977ae2fdc777c63b6e7d87bc59f7a4160a1b3a766d')}
# Use independently preserved original full stdout hashes, not a recomputed oracle.
def H(p):return hashlib.sha256(p.read_bytes()).hexdigest()
Q=re.compile(r'"(?:\\.|[^"\\])*"')
ASSIGN=re.compile(r'Assign \{ dest: (\S+), value: (.*) \}')
LOCAL=re.compile(r'Local\((.*)\)')
def split(s):
    result=[];depth=[];start=0;quote=False;escape=False; pairs={')':'(',']':'[','}':'{'}
    for i,ch in enumerate(s):
        if quote:
            if escape:escape=False
            elif ch=='\\':escape=True
            elif ch=='"':quote=False
            continue
        if ch=='"':quote=True;continue
        if ch in '([{':depth.append(ch)
        elif ch in ')]}':
            if not depth or depth.pop()!=pairs[ch]:return None
        elif ch==',' and not depth:result.append(s[start:i].strip());start=i+1
    if quote or depth:return None
    if s[start:].strip():result.append(s[start:].strip())
    return result
def rv(s):
    if s.endswith(' }') and ' { ' in s:
        kind,body=s.split(' { ',1);fields=split(body[:-2]); 
        if fields is None:return kind,None
        d={}
        for x in fields:
            k,sep,v=x.partition(': ')
            if not sep or k in d:return kind,None
            d[k]=v
        return kind,d
    return s.split('(',1)[0],{}
def op_local(s):
    if s is None:return None
    m=LOCAL.fullmatch(s)
    return m[1] if m else None
def op_list(s):
    if s is None or not s.startswith('[') or not s.endswith(']'):return None
    return split(s[1:-1])
def used(s):
    # Strip quoted payloads before collecting actual Operand::Local tags.
    s=Q.sub('""',s);vals=[]
    for m in re.finditer(r'\bLocal\(',s):
        i=m.end();j=i;n=1
        while j<len(s) and n:
            if s[j]=='(':n+=1
            elif s[j]==')':n-=1
            j+=1
        if n:raise ValueError('unterminated Local')
        vals.append(s[i:j-1])
    return vals
def parse_mir(path):
    lines=path.read_text().splitlines()
    mh=re.match(r'LINKED modules=(\d+) functions=(\d+) classes=(\d+) ranges=',lines[0]);assert mh,lines[:2]
    modules={};functions={};f=None; unknown=[]
    for line in lines:
        if line.startswith('MODULE '):
            m=re.fullmatch(r'MODULE (\S+) name="([^"]+)" file="([^"]+)" init=(\S+) execution=(.*)',line)
            if not m:unknown.append(line[:300]);continue
            modules[m[1]]=dict(name=m[2],file=m[3],init=m[4],execution=m[5])
        elif line.startswith('FN '):
            m=re.match(r'FN (\S+) owner=(\S+) name=.*? codegen="([^"]+)" file=.*? core=.*? definition=.*? entry=(\S+) params=(.*?) ret=(.*?) env=(.*?) state=(.*?) regions=(.*)',line)
            if m:
                f=dict(id=m[1],owner=m[2],codegen=m[3],entry=m[4],params=m[5],ret=m[6],env=m[7],state=m[8],regions=m[9],locals={},blocks={})
                assert m[1] not in functions;functions[m[1]]=f
            else:unknown.append(line[:300]);f=None
        elif line.startswith('LOCAL '):
            m=re.fullmatch(r'LOCAL (\S+) (.*)',line)
            if f is None or not m:unknown.append(line[:300]);continue
            d=m[2]
            ty=re.search(r'\bty: ([^, }]+)',d)
            cell=re.search(r'\bis_cell: (true|false)',d)
            name=re.search(r'\bname: (None|Some)',d)
            if not ty or not cell or not name:unknown.append(line[:300])
            f['locals'][m[1]]=dict(ty=ty[1] if ty else None,cell=cell[1] if cell else None,name=name[1] if name else None)
        elif line.startswith('BB ') and ' SITE ' in line:
            m=re.fullmatch(r'BB (\S+) SITE (\d+): (.*)',line)
            if f is None or not m:unknown.append(line[:300]);continue
            b=f['blocks'].setdefault(m[1],dict(stmts={},term=None));i=int(m[2]);assert i==len(b['stmts'])
            b['stmts'][i]=m[3]
        elif line.startswith('BB ') and ' TERM ' in line:
            m=re.fullmatch(r'BB (\S+) TERM (.*)',line)
            if f is None or not m:unknown.append(line[:300]);continue
            b=f['blocks'].setdefault(m[1],dict(stmts={},term=None));assert b['term'] is None;b['term']=m[2]
    assert len(modules)==int(mh[1]) and len(functions)==int(mh[2]) and not unknown,unknown[:8]
    assert all(f['blocks'] and f['entry'] in f['blocks'] and all(b['term'] is not None for b in f['blocks'].values()) for f in functions.values())
    assert all(x['init'] in functions for x in modules.values())
    return modules,functions
def get(s):
    a=ASSIGN.fullmatch(s)
    if a:return a[1],*rv(a[2]),a[2]
    if s.startswith('Eval(') and s.endswith(')'):return None,*rv(s[5:-1]),s[5:-1]
    return None,s.split('(',1)[0].split(' { ',1)[0],{},s
def private(f,l):
    d=f['locals'].get(l)
    return d and d['cell']=='false' and d['name']=='None' and l not in f['params'] and l not in f['env'] and l not in f['state']
def exact_box(f,d):
    if d is None or d.get('from') not in ('I64','F64','Bool','Str'):return None
    typ=d['from'];v=d.get('value','');l=op_local(v);t=f['locals'].get(l,{})
    if l is not None and t.get('ty')==typ and t.get('cell')=='false':return (typ,'typed-local-not-necessarily-dynamic')
    # Actual CLR type is inferred only from Box ABI + exact typed MIR operand.
    return (typ,'direct-literal') if re.fullmatch(r'Const\('+typ+r'\(.*\)\)',v) else None
def exact_transfer(f,state,st):
    dest,k,d,raw=get(st); d=d or {}
    value=None
    if dest is not None and private(f,dest):
        if k=='Box':value=exact_box(f,d)
        elif k=='Use':
            value=state.get(op_local(raw[4:-1])) if raw.startswith('Use(') else None
    # User-visible calls, arbitrary field/global writes and opaque effects are a deliberately
    # stronger barrier than immutable value analysis needs; not a general alias analysis.
    if k not in ('Box','Use','Binary','Unary','Cast','Unbox','UnboxExactI64','UnboxExactF64','IsBoxedI64','IsBoxedF64','Line'):
        state.clear()
    if dest is not None:
        state.pop(dest,None)
        if value is not None:state[dest]=value
def successors(f,b):
    t=b['term']
    if t.startswith(('Return','Raise','Unreachable')):return []
    # Exact actual block ID tokens. No guessed block labels.
    if t.startswith(('Goto','Branch')):
        found=[(m.start(),label) for label in f['blocks'] for m in re.finditer(re.escape(label),t)]
        labels=[label for _,label in sorted(found)]
        if len(labels)==(1 if t.startswith('Goto') else 2):return labels
    return None
def flow(f):
    if not f['owner'].startswith('Some(') or f['regions']!='[]' or any(b['term'].startswith('Suspend') for b in f['blocks'].values()):return {},'owner/eh/suspend'
    if any(get(st)[1]=='InstanceZeroCall' for b in f['blocks'].values() for st in b['stmts'].values()):return {},'opaque-frame'
    succ={k:successors(f,b) for k,b in f['blocks'].items()}
    if any(v is None for v in succ.values()):return {},'unknown-terminator'
    states={f['entry']:{}};todo=C.deque([f['entry']]);visits=0
    while todo:
        bb=todo.popleft();visits+=1
        if visits>len(f['blocks'])*128+32:return {},'nonconverged'
        vals=states[bb].copy()
        for st in f['blocks'][bb]['stmts'].values():exact_transfer(f,vals,st)
        for s in succ[bb]:
            v=vals.copy() if s not in states else {k:x for k,x in states[s].items() if vals.get(k)==x}
            if s not in states or states[s]!=v:states[s]=v;todo.append(s)
    return states,None
def family(k,d):
    if k in ('DynBinary','DynCompare','DynUnary','DynTruthy','DynCallValue','DynCallMethod'):return k
    if k=='Call' and d:
        cal=d.get('callee','')
        if cal in ('Runtime(DynBinary)','Runtime(DynRichCompareValue)','Runtime(DynCompare)','Runtime(DynUnary)','Runtime(DynTruthy)'):return cal
    return None
def ilfamily(target):
    if target=='RyuPy.Runtime.PyPic::Binary':return 'DynBinary'
    if re.fullmatch(r'RyuPy\.Runtime\.PyPic::CallValue[0-3]',target):return 'DynCallValue'
    if re.fullmatch(r'RyuPy\.Runtime\.PyPic::Call(?:Captured)?Method[0-3]',target):return 'DynCallMethod'
    if target=='RyuPy.Runtime.PyOps::Unary':return 'DynUnary'
    if target=='RyuPy.Runtime.PyOps::CompareValue':return 'Runtime(DynRichCompareValue)'
    if target=='RyuPy.Runtime.PyOps::Truthy':return 'Runtime(DynTruthy)'
    if target=='RyuPy.Runtime.PyOps::Compare':return 'DynCompare'
    return None
ids=[]
for ident,(pe_sha,stdout_sha) in expect.items():
    a=root/(ident+'-actual');pe=a/'emitted-actual.dll';mir=a/'linked-mir.txt';old=json.loads((a/'actual-il-summary.json').read_bytes())
    assert H(pe)==pe_sha==old['assembly_sha256'] and H(a/'actual-moved.out')==stdout_sha,(ident,H(a/'actual-moved.out'),stdout_sha)
    dest=out/(ident+'-il-dispatch.json');subprocess.run([reader,pe,dest],check=True)
    actual=json.loads(dest.read_bytes());assert actual['assembly_sha256']==pe_sha and actual['instructions']==old['instructions']
    mods,funcs=parse_mir(mir); fn_init={m['init'] for m in mods.values()}
    actualnames=C.Counter(x['name'] for x in actual['methods'])
    cil=C.Counter(x['target'] for x in actual['dispatch_calls'])
    ilper=C.Counter((x['method'],ilfamily(x['target'])) for x in actual['dispatch_calls'] if ilfamily(x['target']))
    totals=C.Counter();opcodes=C.Counter();typing=C.Counter();block_status=C.Counter();strict=C.Counter();candidate=[];per=C.Counter();candidatefuncs=C.defaultdict(set);samples=C.defaultdict(list);opaque_fs=0
    for f in funcs.values():
        state_inputs,blocked=flow(f);block_status[blocked or 'must-facts-qualified']+=1
        defcount=C.Counter();usecount=C.Counter()
        for b in f['blocks'].values():
            for st in b['stmts'].values():
                d,k,parts,raw=get(st)
                if d:defcount[d]+=1
                usecount.update(used(raw))
            usecount.update(used(b['term']))
        for bid,b in f['blocks'].items():
            known=state_inputs.get(bid,{}).copy()
            eligible=blocked is None and bid in state_inputs
            fresh={}
            for site,st in b['stmts'].items():
                d,k,parts,raw=get(st)
                fam=family(k,parts)
                parts=parts or {}
                if k=='Binary' or k=='Unary' or k=='Cast':typing[k]+=1
                if k=='Call':
                    cal=parts.get('callee','')
                    if not cal.startswith('Runtime('):typing['Call:'+cal.split('(',1)[0]]+=1
                    elif cal.startswith('Runtime(') and re.search(r'(I64|F64|Vector|Numeric|ListGet)',cal):typing['Runtime:'+cal]+=1
                if k=='CallWithArgs' and parts.get('callee') in ('MakeList','MakeTuple','MakeSet','MakeDict'):typing[k+':'+parts['callee']]+=1
                if fam:
                    totals[fam]+=1;per[(f['codegen'],fam)]+=1
                    if parts.get('op'):opcodes[fam+':'+parts['op']]+=1
                    if len(samples[fam])<3:samples[fam].append({'fn':f['codegen'],'block':bid,'site':site,'raw':raw[:1000]})
                    variant=None
                    if eligible:
                        if k in ('DynBinary','DynCompare'):
                            left=known.get(op_local(parts.get('lhs')));right=known.get(op_local(parts.get('rhs')))
                            if left and right:
                                if k=='DynBinary' and parts.get('inplace')!='false':pass
                                else:variant='exact-boxed-primitive-pair:'+left[0]+':'+right[0]+':'+left[1]+':'+right[1]
                        elif k in ('DynUnary','DynTruthy'):
                            kind=known.get(op_local(parts.get('operand') or parts.get('value')))
                            if kind:variant='exact-boxed-primitive-unary:'+kind[0]+':'+kind[1]
                        elif fam in ('Runtime(DynRichCompareValue)','Runtime(DynTruthy)'):
                            args=op_list(parts.get('args'))
                            if args is not None:
                                if fam=='Runtime(DynRichCompareValue)' and len(args)==3 and re.fullmatch(r'Const\(I64\([1-6]\)\)',args[0]):
                                    left=known.get(op_local(args[1]));right=known.get(op_local(args[2]))
                                    if left and right:variant='exact-boxed-primitive-pair:'+left[0]+':'+right[0]+':'+left[1]+':'+right[1]
                                elif fam=='Runtime(DynTruthy)' and len(args)==1:
                                    kind=known.get(op_local(args[0]))
                                    if kind:variant='exact-boxed-primitive-unary:'+kind[0]+':'+kind[1]
                        elif k=='DynCallValue':
                            arglist=op_list(parts.get('args'))
                            producer=fresh.get(op_local(parts.get('callee')))
                            if producer and producer[0]=='function' and arglist is not None:variant='fresh-single-use-function-call'
                        elif k=='DynCallMethod':
                            producer=fresh.get(op_local(parts.get('obj')))
                            if producer and producer[0] in ('MakeList','MakeTuple','MakeDict','MakeSet') and parts.get('captured')=='None':
                                variant='fresh-single-use-container-method:'+producer[0]
                    if variant:
                        strict[fam+'|'+variant]+=1
                        if f['id'] not in fn_init:candidatefuncs[fam+'|'+variant].add(f['codegen'])
                        candidate.append({'family':fam,'variant':variant,'fn':f['codegen'],'fn_id':f['id'],'owner':f['owner'],'is_module_init':f['id'] in fn_init,'block':bid,'site':site,'mir':raw[:1000],'actual_il_dispatches_in_same_method':ilper.get((f['codegen'],fam),0),'not_semantic_or_dynamic_proof':True})
                # Single-use fresh function/container only. Non-line/non-pure intervening effects kill.
                if k not in ('Box','Use','Binary','Unary','Cast','Unbox','UnboxExactI64','UnboxExactF64','IsBoxedI64','IsBoxedF64','Line'):fresh.clear()
                if d:
                    fresh.pop(d,None)
                    if eligible and private(f,d) and defcount[d]==1 and usecount[d]==1:
                        if k=='CallWithArgs' and parts.get('callee') in ('MakeList','MakeTuple','MakeDict','MakeSet'):
                            fresh[d]=(parts['callee'],site)
                        elif k=='MakeFunction' and parts.get('instance_context')=='None' and parts.get('env')=='[]' and parts.get('defaults')=='[]':
                            fresh[d]=('function',site)
                exact_transfer(f,known,st)
    # The original exhaustive observer counted the two dynamic call forms independently.
    line=mir.read_text().splitlines()
    for fam,prefix in [('DynCallValue','REP_COUNT dynamic-positional:'),('DynCallMethod','REP_COUNT dynamic-method-positional:')]:
        exp=sum(int(x.rsplit('\t',1)[1]) for x in line if x.startswith(prefix))
        assert exp==totals[fam],(ident,fam,exp,totals[fam])
    # Source method identity and direct CIL PIC call correspondence; never classify a site
    # if actual physical calls per owning method do not support the count.
    mismatch=[]
    for (fn,fam),n in per.items():
        if fam not in ('DynBinary','DynCallValue','DynCallMethod','DynUnary','DynCompare','Runtime(DynRichCompareValue)','Runtime(DynTruthy)'):continue
        if actualnames.get(fn)!=1 or ilper.get((fn,fam),0)!=n:mismatch.append({'fn':fn,'family':fam,'mir':n,'il':ilper.get((fn,fam),0),'actual_method_count':actualnames.get(fn,0)})
    for k,n in ilper.items():
        if per.get(k,0)!=n and not any((x['fn'],x['family'])==k for x in mismatch):mismatch.append({'fn':k[0],'family':k[1],'mir':per.get(k,0),'il':n,'actual_method_count':actualnames.get(k[0],0)})
    qualified=[x for x in candidate if x['family'] in ('DynBinary','DynCallValue','DynCallMethod','DynUnary','DynCompare','Runtime(DynRichCompareValue)','Runtime(DynTruthy)') and not any(y['fn']==x['fn'] and y['family']==x['family'] for y in mismatch)]
    qcount=C.Counter(x['family']+'|'+x['variant'] for x in qualified)
    qf=C.defaultdict(set)
    for x in qualified:
        if not x['is_module_init']:qf[x['family']+'|'+x['variant']].add(x['fn'])
    material={k:{'sites':n,'family':k.split('|')[0],'family_sites':totals[k.split('|')[0]],'ordinary_functions':len(qf[k]),'static_material_screen': n>=10 and n*10>=totals[k.split('|')[0]] and len(qf[k])>=2 and ('typed-local-not-necessarily-dynamic' in k or 'fresh-single-use' in k)} for k,n in qcount.items()}
    result=dict(id=ident,actual_pe=pe_sha,actual_mir_sha=H(mir),actual_output_sha=stdout_sha,actual_functions=len(funcs),actual_modules=len(mods),blocks=sum(len(f['blocks']) for f in funcs.values()),typed_existing=typing,dyn_mir=totals,dyn_ops=opcodes,actual_il_calls=cil,cfg_status=block_status,physical_pic_count_mismatches=mismatch,strict_shapes_unqualified=strict,strict_unqualified_origin_functions={k:len(v) for k,v in candidatefuncs.items()},strict_physical_shapes=material,candidate_rows=qualified,sample_dynamic=samples,static_only=True)
    (out/(ident+'-native-coverage.json')).write_text(json.dumps(result,sort_keys=True,indent=2)+'\n')
    print('ACTUAL_NATIVE_COVERAGE',json.dumps({k:v for k,v in result.items() if k not in ('candidate_rows','sample_dynamic','physical_pic_count_mismatches')}|{'mismatch_count':len(mismatch),'mismatch_examples':mismatch[:6],'candidate_examples':qualified[:8],'dynamic_examples':samples},sort_keys=True),flush=True)
    ids.append(result)
common=C.Counter(k for r in ids for k,v in r['strict_physical_shapes'].items() if v['static_material_screen'])
print('STATIC_MATERIAL_CROSS_APP_ONLY',dict(common),'common_at_least_two',[k for k,n in common.items() if n>=2],flush=True)
