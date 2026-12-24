"""Read-only exact prior final MIR site census, never executes or recompiles an app."""
import ast, json, pathlib, re, sys, runpy, collections
P=pathlib.Path
harness=P(__file__).resolve().parent
root=P(sys.argv[1]); out=P(sys.argv[2]); out.mkdir(exist_ok=True)
prev={'binaryornot':('binaryornot-full-wheel-classification-actual','078b806111e4281a270f14c98a51c1f25c49569f1a99dadfb066b0b453d04612'),
      'wcwidth':('wcwidth-original-startup-api-actual','10683dc8c9f1078115ac1df939f46fe4c363728fbd8ab7ff4a7622246425ee95')}
import hashlib
H=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
allresults={}
for name,(folder,expected_dll) in prev.items():
    source=root/name/folder
    if not source.is_dir():
        print('ACTUAL_PACKED_KEY_ARTIFACT_UNAVAILABLE',name,flush=True);continue
    mir=source/'linked-mir.txt';dll=source/'emitted-actual.dll';il=source/'actual-il-summary.json'
    assert H(dll)==expected_dll and json.loads(il.read_bytes())['assembly_sha256']==expected_dll
    original_argv=sys.argv
    try:
        sys.argv=[str(harness/'literal_tree.py'),str(mir),str(il),str(out/(name+'-shape-check.json'))]
        ns=runpy.run_path(str(harness/'literal_tree.py'))
    finally:sys.argv=original_argv
    raw=ns['raw'];nodes=ns['nodes'];roots=ns['roots'];uses=ns['uses'];blockstmts=ns['blockstmts'];modules=ns['modules'];functions=ns['functions'];assert ns['coverage']
    assign=ns['assign'];box=ns['box'];tuple_pattern=ns['tuple_pattern'];local_pattern=ns['local_pattern']
    defs=collections.Counter();decls={};original_box_sites={};box_by_key=collections.defaultdict(set);fn_ok={};opaque=set();f=None
    for line in raw:
        if line.startswith('FN '):
            m=re.match(r'FN (\S+) owner=.*? codegen="[^"]+" file=.*? core=(\S+) definition=.*? entry=\S+ params=(\[.*?\]) ret=.*? env=(\S+) state=(\S+) regions=(.*)$',line)
            if m:
                f=m[1];fn_ok[f]=(m[2]=='Ordinary' and m[3]=='[]' and m[4]=='None' and m[5]=='None' and m[6]=='[]')
            else:f=None
        elif f is not None and line.startswith('LOCAL '):
            m=re.fullmatch(r'LOCAL (\S+) LocalDecl \{ ty: Dynamic, name: None, is_cell: false \}',line)
            if m:decls[f,m[1]]=True
        elif f is not None and (line.startswith('BB ') or line.startswith('LOCAL ')):
            if 'InstanceZeroCall' in line or (' TERM ' in line and 'Suspend {' in line):opaque.add(f)
    operand_sources={}
    for (f,b),stmts in blockstmts.items():
        defs_local={}
        for i,st in sorted(stmts.items()):
            a=assign.fullmatch(st)
            if not a:continue
            dest,rv=a.groups();defs[f,dest]+=1
            k=(f,b,i)
            m=box.fullmatch(rv)
            if m:original_box_sites[k]=(dest,int(m[1]));box_by_key[int(m[1])].add(k)
            m=tuple_pattern.fullmatch(rv)
            if m:
                args=m[1].split(', ') if m[1] else []
                srcs=[]
                for arg in args:
                    x=local_pattern.fullmatch(arg)
                    if x is None or x[1] not in defs_local:srcs=[];break
                    srcs.append(defs_local[x[1]])
                if args and len(srcs)==len(args):operand_sources[k]=srcs
            defs_local[dest]=k
    expected_literal=sum(int(line.rsplit('\t',1)[1]) for line in raw if line.startswith('REP_COUNT box-i64-literal\t'))
    assert len(original_box_sites)==expected_literal and all(k in uses for k in original_box_sites),(len(original_box_sites),expected_literal)
    admitted_sites=set();admitted_roots=[];reject=collections.Counter();value_owners=collections.defaultdict(set)
    for r in roots:
        if not r['private_contiguous_shape']:reject['prior-private-contiguous-failed']+=1;continue
        f,b,i=r['function'],r['bb'],r['site'];key=(f,b,i);node=nodes[key]
        tree=node['tree_nodes'];leaf={(f,b,j) for j in node['leaf_sites']}
        reason=[]
        if not fn_ok.get(f,False) or f in opaque:reason.append('fn-owner-param-frame-or-eh-unknown')
        if f not in modules:reason.append('not-module-init')
        parent_map=collections.defaultdict(list)
        for parent in tree:
            if parent not in operand_sources:reason.append('operand-origin-unknown');continue
            for child in operand_sources[parent]:parent_map[child].append(parent)
        for item in leaf|(tree-{key}):
            if item in leaf:
                if item not in original_box_sites:reason.append('leaf-not-exact-I64');continue
                d,v=original_box_sites[item]
            else:d=nodes[item]['dest']
            if not decls.get((f,d),False) or defs[f,d]!=1:reason.append('named-cell-or-nonunique-def')
            parents=parent_map.get(item,[])
            if len(parents)!=1:reason.append('not-exactly-one-tree-use');continue
            k=parents[0];mb=re.search(r'\((\d+)\)$',k[1])
            if mb is None or uses.get(item)!=[(int(mb[1]),k[2])]:reason.append('escape-or-other-use')
        positions={x[2] for x in tree|leaf}
        # Initial strict optimization does not remove or move any source line event between leaf/child and root.
        if any(j not in positions for j in range(min(positions),i+1)):reason.append('intervening-line-or-other')
        if admitted_sites&leaf:reason.append('overlap-other-root')
        if reason:
            for x in set(reason):reject[x]+=1
            continue
        admitted_sites.update(leaf)
        for item in leaf:value_owners[original_box_sites[item][1]].add(r['owner']['name'])
        def depth(node_id):
            children=nodes[node_id]['children']
            return 1+max((depth(ch) for ch in children),default=0)
        admitted_roots.append({'owner':r['owner'],'f':f,'bb':b,'site':i,'leaves':len(leaf),'tuple_nodes':len(tree),
                              'depth':depth(key),'max_arity':max(nodes[x]['arity'] for x in tree),
                              'hypothetical_utf16_units_with_5_unit_header':5+len(leaf)+2*len(tree)})
    used_keys={original_box_sites[k][1] for k in admitted_sites}
    packed_only={v for v in used_keys if box_by_key[v]<=admitted_sites}
    shared=used_keys-packed_only
    assert len(packed_only)+len(shared)==len(used_keys)
    # This is a complete linked-MIR key census, not proof against CLR reflection or other emitted references.
    # No field deletion authority, no actual managed allocated bytes or RSS.
    n={'artifact':name,'actual_pe_sha':expected_dll,'all_linked_box_i64_literal_sites':len(original_box_sites),
       'all_i64_literal_keys':len(box_by_key),'strict_module_init_root_shapes':len(admitted_roots),'strict_leaf_sites':len(admitted_sites),
       'strict_tuple_nodes':sum(r['tuple_nodes'] for r in admitted_roots),'max_depth':max((r['depth'] for r in admitted_roots),default=0),
       'max_arity':max((r['max_arity'] for r in admitted_roots),default=0),'max_leaves':max((r['leaves'] for r in admitted_roots),default=0),
       'packed_pool_keys':len(used_keys),'packed_only_keys_in_complete_MIR':len(packed_only),'shared_keys_in_complete_MIR':len(shared),
       'packed_keys_across_multiple_module_owners':sum(len(v)>1 for v in value_owners.values()),
       'logical_pool_reference_payload_B_at_8B_per_ref':8*len(used_keys),
       'logical_old_reference_slots_replaced_B_if_packed_only_field_not_observable':8*len(packed_only),
       'logical_duplicate_shared_reference_payload_B':8*len(shared),
       'hypothetical_encoded_utf16_payload_B':2*sum(r['hypothetical_utf16_units_with_5_unit_header'] for r in admitted_roots),
       'reject_reason_root_counts':dict(reject),'default_field_removal_authority':False,'runtime_allocation_or_resident_proof':False,
       'actual_roots':admitted_roots}
    (out/(name+'-strict-packed-key-inventory.json')).write_text(json.dumps(n,indent=2,sort_keys=True))
    print('ACTUAL_PACKED_KEY_CENSUS',json.dumps({k:v for k,v in n.items() if k!='actual_roots'},sort_keys=True),flush=True)
    allresults[name]=n
assert len(allresults)==2,'one or both independently authorized receipts unavailable; preserve known result'
