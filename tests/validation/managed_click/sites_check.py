"""Read real MethodDef/ldftn identity. No report-generated aliases or weaker validator."""
from collections import Counter, defaultdict
from pathlib import Path
import json, runpy, sys, hashlib, copy

def render(pe, metadata):
    saved=sys.argv
    try:
        sys.argv=[str(metadata),str(pe)]
        m=runpy.run_path(str(metadata))
    finally:
        sys.argv=saved
    tables,s=m['tables'],m['string']
    def signature(blob):
        # Only the fixed static PE's primitive, external-class and vector ABI.
        stream=iter(bytes.fromhex(blob))
        def part():
            tag=next(stream)
            if tag==1:return 'void'
            if tag==14:return 'string'
            if tag==29:return part()+'[]'
            assert tag==18,tag
            coded=next(stream)
            assert coded<128 and coded&3==1 and coded>>2
            scope,name,space=tables[1][(coded>>2)-1]
            assert scope&3==2 and scope>>2
            assembly=s(tables[35][(scope>>2)-1][6])
            assert assembly in ('System.Runtime','RyuPy.Runtime')
            return '['+assembly+']'+s(space)+'.'+s(name)
        assert next(stream)==0
        count=next(stream)
        assert count<128
        ret=part()
        args=[part() for _ in range(count)]
        assert next(stream,None) is None
        return 'static '+ret+' ('+', '.join(args)+')'
    return signature

def measure(data,pe,metadata):
    methods=data['methods']
    assert len(methods)==1168 and data['sha256']==hashlib.sha256(pe.read_bytes()).hexdigest()
    slots=Counter()
    items={}
    for i,m in enumerate(methods,1):
        info=m['method']
        owner=info['owner']
        assert m['token']==hex(0x6000000+i)
        body=m['body']
        items[m['token']]=dict(info,slot=slots[owner],flags=m['flags'],il=body['il_sha256'] if body else None)
        slots[owner]+=1
    assert slots['RyuPy.Generated.Module']==1144
    render_sig=render(pe,metadata)
    refs=[]
    for m in methods:
        for index,op in enumerate((m['body'] or {}).get('instructions',[])):
            if op['opcode']!='0xfe06':continue
            source=m['token']
            target=op['token']
            assert items[source]['flags']&16 and items[target]['flags']&16
            assert op['target']=={k:items[target][k] for k in ('owner','name','signature_hex')}
            for token in (source,target):
                item=items[token]
                item['signature']=render_sig(item['signature_hex'])
            refs.append(dict(source=source,target=target,instruction=index,offset=op['offset']))
    assert len(refs)==len({(r['source'],r['instruction']) for r in refs})==629
    return dict(sha=data['sha256'],methods=items,refs=refs)

def identity(m):
    return (m['owner'],m['name'],m['signature_hex'])

def projection(obj,unique):
    items=obj['methods']
    freq=Counter(map(identity,items.values()))
    groups=defaultdict(list)
    for ref in obj['refs']:
        m=items[ref['source']]
        groups[identity(m)+(ref['instruction'],)].append(ref)
    if unique:
        assert len(freq)==len(items)==1168 and len(groups)==len(obj['refs'])==629
        return
    assert sum(c for c in freq.values() if c>1)==242
    assert sum(c>1 for c in freq.values())==83
    assert len(groups)==624
    rows=[]
    for key,refs in groups.items():
        if len(refs)==1:continue
        owner,name,sig,ix=key
        assert owner=='RyuPy.Generated.Module' and name=='m6_<genexpr>'
        rows.append((ix,[items[r['source']]['slot'] for r in refs],[items[r['target']]['name'] for r in refs]))
    assert sorted(rows)==[(8,[275,288,292,293,295],['m6_<genexpr>$state_resume'+str(i) for i in [141,154,158,159,161]]),
        (9,[284,286],['m6_<genexpr>$resume150','m6_<genexpr>$resume152'])]

def compare(old,new):
    projection(old,False)
    projection(new,True)
    assert old['refs']==new['refs']
    freq=Counter(map(identity,old['methods'].values()))
    assert old['methods'].keys()==new['methods'].keys()
    reserved={m['name'] for m in old['methods'].values() if m['owner']=='RyuPy.Generated.Module'}
    for token,m in old['methods'].items():
        expected=m.copy()
        if freq[identity(m)]>1:
            assert m['owner']=='RyuPy.Generated.Module'
            newname=m['name']+'$cil$'+str(m['slot'])
            while newname in reserved:newname+='$'
            reserved.add(newname)
            expected['name']=newname
        assert expected==new['methods'][token],(token,expected,new['methods'][token])

def audit(report,obj):
    items=obj['methods']
    def desc(m):return m['owner'],m['name'],m['signature']
    positions={(desc(items[r['source']]),r['instruction']):desc(items[r['target']]) for r in obj['refs']}
    assert len(positions)==len(report)==629
    for ref in report:
        site=ref['site']
        key=desc(site['source_method']),site['instruction']
        assert key in positions and positions.pop(key)==desc(ref['target']),ref
    assert not positions

def negatives(data,obj):
    refs=data['emitted_delegate_references']
    audit(refs,obj)
    rows=[i for i,r in enumerate(refs) if r['site']['source_method']['name'].startswith('m6_<genexpr>$cil$') and r['site']['instruction']==8]
    assert len(rows)==5
    i,j=rows[:2]
    for case in ('duplicate','wrong target','swapped body','missing','wrong signature'):
        trial=copy.deepcopy(refs)
        if case=='duplicate':trial[i]=trial[j]
        if case=='wrong target':trial[i]['target']=trial[j]['target']
        if case=='swapped body':trial[i]['site'],trial[j]['site']=trial[j]['site'],trial[i]['site']
        if case=='missing':trial.pop()
        if case=='wrong signature':trial[i]['site']['source_method']['signature']+='?'
        try:audit(trial,obj)
        except AssertionError:continue
        raise AssertionError(case)
    from manifest_verify import validate_schema,ManifestError
    trial=copy.deepcopy(data)
    trial['emitted_delegate_references'][i]=trial['emitted_delegate_references'][j]
    try:validate_schema(trial,'linux-x64','10.0.404',expected_instance_modules=())
    except ManifestError as exc:
        assert str(exc)=='重复发射引用位置'
    else:raise AssertionError('legacy duplicate accepted')
