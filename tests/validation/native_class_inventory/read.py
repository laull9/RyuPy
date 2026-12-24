import pathlib,re,collections,json,os
root=pathlib.Path(os.environ['CLASS_RECEIPT'])
for pkg in ('tomli','texttable','docopt'):
    path=root/(pkg+'-linked-class-effects.txt')
    lines=path.read_text().splitlines()
    fns=[];current=None
    for l in lines:
        if l.startswith('FN '):
            current={'header':l,'sites':[]}
            fns.append(current)
        elif l.startswith('BB ') and current is not None:
            current['sites'].append(l)
    print("ACTUAL_RECEIPT_PROJECT",pkg,lines[0],len(fns),flush=True)
    for f in fns:
        sites=f['sites']
        for s in sites:
            if 'Runtime(MakeClass)' not in s and 'Runtime(PrepareRuntimeDerivedClass)' not in s: continue
            m=re.search(r'Assign \{ dest: (Idx::<LocalDecl>\(\d+\))',s)
            assert m,(pkg,s)
            local=m.group(1)
            arg='Local('+local+')'
            name=re.search(r'Const\(Str\("([^"]+)"\)\)',s)
            cls=name.group(1) if name else '?'
            print("ACTUAL_CLASS_CREATION",pkg,cls,f['header'].split(' params=')[0],s)
            related=[x for x in sites if arg in x and ('Runtime(SetAttr)' in x or 'Runtime(Finalize' in x or 'SetGlobal' in x or 'Runtime(InstanceClassCellGuard)' in x or 'Runtime(DeclareDataclass)' in x or 'Runtime(Decorate)' in x or 'ClassNamespaceGet' in x)]
            print("ACTUAL_CLASS_RECEIVER_SITES",pkg,cls,len(related))
            for x in related: print("CLASS_RECEIVER",x[:1400])
    methods=[]
    for f in fns:
        if 'name: "self"' not in f['header']:continue
        writes=[x for x in f['sites'] if 'Runtime(SetAttr)' in x or 'SetField {' in x]
        reads=[x for x in f['sites'] if 'Runtime(DynGetAttr)' in x or 'GetField {' in x]
        calls=[x for x in f['sites'] if 'DynCallMethod {' in x]
        def attrnames(ss):
            return collections.Counter(x.split('Const(Str("',1)[1].split('"))',1)[0] for x in ss if 'Const(Str("' in x)
        if writes or reads:
            methods.append((f['header'].split(' params=')[0],dict(attrnames(writes)),dict(attrnames(reads)),len(calls)))
    for n,w,r,c in methods:print("ACTUAL_INSTANCE_METHOD_LOOKUP",pkg,n,"writes=",w,"reads=",r,"calls=",c)
    print("ACTUAL_RECEIPT_END",pkg,"explicitly discovery not authority admission")
