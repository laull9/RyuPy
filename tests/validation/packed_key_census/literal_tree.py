"""Static source-owner/tree inventory of actual linked final MIR; no transform or allocation count."""
import ast,json,pathlib,re,sys,hashlib,collections
P=pathlib.Path
mir=P(sys.argv[1]);il=P(sys.argv[2]);output=P(sys.argv[3])
raw=mir.read_text(encoding='utf-8').splitlines();meta=json.loads(il.read_bytes())
modules={};functions={};sites={};uses={};blockstmts=collections.defaultdict(dict)
fid=None
for line in raw:
    if line.startswith('MODULE '):
        m=re.fullmatch(r'MODULE (\S+) name="([^"]+)" file="([^"]+)" init=(\S+) execution=.*',line)
        if m:modules[m[4]]={'module_id':m[1],'name':m[2],'file':m[3]}
    elif line.startswith('FN '):
        m=re.match(r'FN (\S+) owner=\S+ name=.*? codegen="([^"]+)" file=',line)
        if m:fid=m[1];functions[fid]={'codegen':m[2],'empty_regions':line.endswith('regions=[]')}
        else:fid=None
    elif fid is not None and line.startswith('BB ') and ' SITE ' in line:
        m=re.fullmatch(r'BB (\S+) SITE (\d+): (.*)',line)
        if m:blockstmts[fid,m[1]][int(m[2])]=m[3]
    elif line.startswith('REP_SITE '):
        m=re.fullmatch(r'REP_SITE (\S+) (\S+) (\d+) dest=(\S+) kind=(\S+) uses=(.*) shape=(\S+)',line)
        if m:
            try:u=ast.literal_eval(m[6])
            except Exception:continue
            uses[m[1],m[2],int(m[3])]=u
assert modules and functions and blockstmts,{'modules':len(modules),'functions':len(functions),'blocks':len(blockstmts),'sample':raw[:8]}
assign=re.compile(r'Assign \{ dest: (\S+), value: (.*) \}')
box=re.compile(r'Box \{ value: Const\(I64\((-?\d+)\)\), from: I64 \}')
tuple_pattern=re.compile(r'CallWithArgs \{ callee: MakeTuple, prefix: \[\], args: \[(.*)\] \}')
local_pattern=re.compile(r'Local\((\S+)\)')
nodes={};children=collections.defaultdict(set);all_literal_tuples=0;module_init_tuples=0
for (f,b),stmts in blockstmts.items():
    current={}
    for i,st in sorted(stmts.items()):
        a=assign.fullmatch(st)
        if not a:continue
        dest,rv=a.groups();prior=current.pop(dest,None)
        m=box.fullmatch(rv)
        if m:
            current[dest]=('scalar',int(m[1]),i)
            continue
        m=tuple_pattern.fullmatch(rv)
        if not m:continue
        all_literal_tuples+=1
        if f not in modules:continue
        module_init_tuples+=1
        args=m[1].split(', ') if m[1] else []
        vals=[]
        for arg in args:
            x=local_pattern.fullmatch(arg)
            if x is None or x[1] not in current:
                vals=[];break
            vals.append(current[x[1]])
        if not vals or len(vals)!=len(args):continue
        key=(f,b,i);leaf_count=0;leaf_sites=set();tree_nodes={key};direct_child_keys=[]
        for val in vals:
            if val[0]=='scalar':
                leaf_count+=1;leaf_sites.add(val[2])
            else:
                child=nodes[val[1]]
                leaf_count+=child['leaf_count'];leaf_sites.update(child['leaf_sites']);tree_nodes.update(child['tree_nodes']);direct_child_keys.append(val[1]);children[val[1]].add(key)
        nodes[key]={'dest':dest,'arity':len(vals),'leaf_count':leaf_count,'leaf_sites':leaf_sites,'tree_nodes':tree_nodes,'children':direct_child_keys}
        current[dest]=('tuple',key)
roots=[]
for key,node in nodes.items():
    if children[key] or node['leaf_count']<64:continue
    f,b,i=key;loc=modules[f];fn=functions[f];reasons=[]
    if not fn['empty_regions']:reasons.append('protected-control')
    # Every nested tuple must be used once and only as one element in its one actual parent.
    # This is a shape screen; source/pool/identity/exceptions still require independent proof.
    for child in node['tree_nodes']-{key}:
        pars=children[child]
        if len(pars)!=1:
            reasons.append('shared-child-root');continue
        parent=next(iter(pars))
        if nodes[parent]['children'].count(child)!=1:
            reasons.append('repeated-child');continue
        # MIR debug block identity includes an arena numeric index. Verify rather than assume.
        mb=re.search(r'\((\d+)\)$',child[1]);pb=re.search(r'\((\d+)\)$',parent[1])
        if mb is None or pb is None or mb[1]!=pb[1] or uses.get(child)!=[(int(pb[1]),parent[2])]:
            reasons.append('child-use-not-exact')
    positions=set(node['leaf_sites'])|{x[2] for x in node['tree_nodes']}
    for j in range(min(positions),i+1):
        if j not in positions and not blockstmts[f,b].get(j,'').startswith('Line('):
            reasons.append('intervening-non-tree-operation');break
    m=[m for m in meta['methods'] if m['name']==fn['codegen']]
    roots.append({'owner':loc,'function':f,'codegen':fn['codegen'],'bb':b,'site':i,'arity':node['arity'],'integer_leaf_occurrences':node['leaf_count'],
        'distinct_leaf_assignment_sites':len(node['leaf_sites']),'distinct_tuple_nodes':len(node['tree_nodes']),
        'private_contiguous_shape':not reasons,'reasons':sorted(set(reasons)),
        'actual_matching_il_methods':m,'not_an_admission_or_dynamic_allocation_count':True})
roots.sort(key=lambda r:-r['integer_leaf_occurrences'])
init_methods=[m for m in meta['methods'] if m['name']=='__init_literals']
expected_tuple=sum(int(line.rsplit('\t',1)[1]) for line in raw if line.startswith('REP_COUNT call-with-args:MakeTuple:'))
expected_header=re.match(r'LINKED modules=(\d+) functions=(\d+)',raw[0]);assert expected_header
coverage=(len(modules)==int(expected_header[1]) and len(functions)==int(expected_header[2]) and set(modules)<=set(functions) and all_literal_tuples==expected_tuple)
summary={'coverage_qualified':coverage,'expected_modules':int(expected_header[1]),'expected_functions':int(expected_header[2]),'expected_tuple_sites':expected_tuple,'actual_assembly_sha':meta['assembly_sha256'],'literal_static_fields':meta.get('literal_static_fields'),'field_definitions':meta.get('field_definitions'),
 'actual_pe_bytes':meta.get('pe_file_bytes'),'literal_initializer_method':init_methods,'static_cil_counts':{k:v for k,v in meta.items() if k!='methods'},
 'module_inits_parsed':len(modules),'function_names_parsed':len(functions),'blocks_parsed':len(blockstmts),'tuple_sites_parsed':all_literal_tuples,
 'module_init_tuple_sites':module_init_tuples,'actual_same_block_pure_integer_tuple_nodes':len(nodes),'large_maximal_static_roots':len(roots),
 'large_static_roots_total_leaf_occurrences':sum(r['integer_leaf_occurrences'] for r in roots),'private_contiguous_shapes':sum(r['private_contiguous_shape'] for r in roots),
 'roots':roots,'statement_site_count_not_execution_allocation_or_proof':True}
output.write_text(json.dumps(summary,indent=2,sort_keys=True)+'\n',encoding='utf-8')
print('ACTUAL_LITERAL_TREE_INVENTORY',json.dumps({k:v for k,v in summary.items() if k!='roots'}|{'top_roots':roots[:10]},sort_keys=True),flush=True)

assert coverage,'raw actual MIR parser coverage incomplete; do not classify absence'
