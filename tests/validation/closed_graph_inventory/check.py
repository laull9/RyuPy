"""固定原Tomli/wcwidth的源库存与静态路径模型；不运行源码、不编RyuPy、不声称准入。"""
import ast,collections,hashlib,json,os,pathlib,re,sys,tempfile
from urllib.parse import urlparse
P=pathlib.Path;root=P.cwd();sys.path.insert(0,str(root/'tests'))
from project_gate_contract import audit_sources,load_inputs
from run_projects_baseline import source_dirs
import fetch_projects
work=P(os.environ['RUNNER_TEMP'])/'closed-graph-source';work.mkdir()
receipts=work/'receipts';receipts.mkdir()
def dump(k,v):(receipts/(k+'.json')).write_text(json.dumps(v,ensure_ascii=False,indent=2,sort_keys=True)+'\n',encoding='utf-8')
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
_,rows=load_inputs(root);locks={}
for line in (root/'tests/projects/lock.tsv').read_text().splitlines():
    if line and not line.startswith('#'):
        n,v,file,digest,url=line.split('\t');locks[n,v]=(file,digest,url)

runtime=root/'runtime/RyuPy.Runtime'
registration=collections.defaultdict(list);csharp={}
for file in sorted(runtime.glob('*.cs')):
    source=file.read_text(encoding='utf-8-sig');lines=source.splitlines()
    literal=[];dynamic=[]
    for i,line in enumerate(lines,1):
        for m in re.finditer(r'PyModules\.RegisterNative(?:Lazy)?\s*\(\s*"([^"]+)"',line):
            name=m.group(1)
            # 单行实际开头，不推断多行委托或factory的所有可达性。
            registration[name].append({'file':file.name,'line':i,'statement_prefix':line.strip()[:240],
                'lexical_factory_types':sorted(set(re.findall(r'\b(Py[A-Z]\w+)\.',line))-{ 'PyModules' })})
        for m in re.finditer(r'PyModules\.Import\s*\(',line):
            arg=line[m.end():].strip();quoted=re.match(r'"([A-Za-z_][\w.]*)"',arg)
            if quoted:literal.append({'line':i,'module':quoted.group(1),'source':line.strip()[:220]})
            else:dynamic.append({'line':i,'source':line.strip()[:220]})
    csharp[file.name]={'literal_module_imports':literal,'nonliteral_or_unparsed_module_imports':dynamic}

# 同普通 driver/module_resolver.rs 的 lexical file-first 子级选择，独立模型；不查宿主site-packages。
def resolve(roots,name):
    parts=name.split('.')
    if not name or any(not re.fullmatch(r'[A-Za-z_]\w*',p) for p in parts):return None
    def child(r,x):
        f=r/(x+'.py')
        if f.is_file():return f,'module'
        f=r/x/'__init__.py'
        return (f,'package') if f.is_file() else None
    selected=next((v for r in roots if (v:=child(r,parts[0]))),None)
    if selected is None:return None
    for item in parts[1:]:
        if selected[1]!='package':return None
        selected=child(selected[0].parent,item)
        if selected is None:return None
    return selected

sensitive_names={'getattr','setattr','delattr','globals','locals','vars','__import__','eval','exec','compile','dir','type','open','input','breakpoint','help'}
sensitive_attrs={'__dict__','__globals__','__builtins__','__class__','__bases__','__mro__','__subclasses__','__getattribute__','__getattr__',
                 'modules','meta_path','path_hooks','path_importer_cache','import_module','find_spec','load_module','exec_module','get_source',
                 'read_text','read_bytes','open','read','write','getenv','environ','__file__','__spec__','__loader__','__path__','__package__'}
dynamic_risk_modules={'importlib','sys','builtins','inspect','ctypes','os','pathlib','pkgutil','types','typing','functools','warnings','weakref'}
def hint(node):
    try:return ast.unparse(node)[:180]
    except Exception:return node.__class__.__name__
def absolute(owner_package,module,level):
    if not level:return module
    parts=owner_package.split('.') if owner_package else []
    if level>len(parts):return None
    base=parts[:len(parts)-level+1]
    if module:base+=module.split('.')
    return '.'.join(base) if base else None

results={}
for ident in ('tomli','wcwidth'):
    row,=[r for r in rows if r['id']==ident]
    locked=work/ident;dist=locked/'_dist';dist.mkdir(parents=True)
    name,version=row['pypi'],row['version'];filename,digest,url=locks[name,version]
    assert row['deps']=='-' and filename.endswith('.tar.gz') and urlparse(url).hostname=='files.pythonhosted.org'
    archive=dist/filename;assert fetch_projects.download(url,archive)==digest
    fetch_projects.extract(archive,locked/(name+'-'+version));audit_sources(root,locked,[row])
    package_roots=[P(p) for p in source_dirs([row],locked)]
    assert len(package_roots)==1 and package_roots[0].is_relative_to(locked)
    package_root=package_roots[0];entry=locked/'entry';entry.mkdir();entryfile=entry/P(row['entry']).name;entryfile.write_bytes((root/'tests/projects'/row['entry']).read_bytes())
    roots=[entry,package_root];native_candidates=collections.defaultdict(list);unknown=collections.defaultdict(list);modules={};queue=[('__main__',entryfile,'entry')];queued={'__main__'}
    def enqueue(name,target):
        if name not in queued:queued.add(name);queue.append((name,*target))
        # 实际普通包父链路径随本次root order固定，非任意namespace补源。
        for i in range(1,len(name.split('.'))):
            prefix='.'.join(name.split('.')[:i]);p=resolve(roots,prefix)
            if p and prefix not in queued:queued.add(prefix);queue.append((prefix,*p))
    def edge(importer,requested,line,member,bind):
        if not requested:return {'source':importer,'line':line,'requested':None,'member':member,'bind':bind,'classification':'unresolved relative/origin'}
        target=resolve(roots,requested)
        child=resolve(roots,requested+'.'+member) if member and member!='*' else None
        if target:
            enqueue(requested,target)
            if child:enqueue(requested+'.'+member,child)
            return {'source':importer,'line':line,'requested':requested,'member':member,'bind':bind,
                    'classification':'locked lexical source model','target':target[0].relative_to(locked).as_posix(),
                    'source_kind':target[1],'possible_child':child[0].relative_to(locked).as_posix() if child else None}
        # 实际C#登记源码的精确同名候选，仍非编译器实际chosen/native API支持。
        classification='native registration source candidate' if requested in registration else 'unresolved external/native candidate'
        record={'source':importer,'line':line,'requested':requested,'member':member,'bind':bind,'classification':classification}
        if requested in registration:native_candidates[requested].append(record)
        else:unknown[requested].append(record)
        return record
    while queue:
        module,path,kind=queue.pop(0);assert path.is_relative_to(locked)
        parsed=ast.parse(path.read_text(encoding='utf-8-sig'),filename=path.name)
        package=module if kind=='package' else module.rpartition('.')[0]
        imports=[];risk=[];dynamic_calls=[];aliases=[];functions=[]
        for n in ast.walk(parsed):
            if isinstance(n,ast.Import):
                for a in n.names:imports.append(edge(module,a.name,n.lineno,None,a.asname or a.name.split('.')[0]))
            elif isinstance(n,ast.ImportFrom):
                for a in n.names:imports.append(edge(module,absolute(package,n.module,n.level),n.lineno,a.name,a.asname or a.name))
            elif isinstance(n,ast.Name) and n.id in sensitive_names:
                risk.append({'line':n.lineno,'kind':'sensitive-name-occurrence','name':n.id,'ctx':type(n.ctx).__name__})
            elif isinstance(n,ast.Attribute) and n.attr in sensitive_attrs:
                risk.append({'line':n.lineno,'kind':'sensitive-attribute-occurrence','name':n.attr,'ctx':type(n.ctx).__name__,'source':hint(n)})
            elif isinstance(n,ast.Assign) and isinstance(n.value,(ast.Name,ast.Attribute)):
                aliases.append({'line':n.lineno,'value':hint(n.value),'targets':[hint(t) for t in n.targets]})
            elif isinstance(n,ast.Call):
                if not isinstance(n.func,(ast.Name,ast.Attribute)):
                    dynamic_calls.append({'line':n.lineno,'form':type(n.func).__name__,'source':hint(n.func)})
            elif isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)):
                params={p.arg for p in n.args.posonlyargs+n.args.args+n.args.kwonlyargs}
                if n.args.vararg:params.add(n.args.vararg.arg)
                if n.args.kwarg:params.add(n.args.kwarg.arg)
                calls=[]
                for inside in ast.walk(n):
                    if isinstance(inside,ast.Call) and isinstance(inside.func,ast.Name) and inside.func.id in params:
                        calls.append({'line':inside.lineno,'parameter':inside.func.id})
                if calls:functions.append({'name':n.name,'line':n.lineno,'callback_candidates':calls})
        modules[module]={'path':path.relative_to(locked).as_posix(),'source_kind':kind,'sha256':sha(path),
            'bytes':path.stat().st_size,'imports':imports,'risk_occurrences':risk,'plain_alias_candidates':aliases,
            'non_name_or_attr_calls':dynamic_calls,'parameter_call_candidates':functions}
    native={}
    for name,edges in native_candidates.items():
        rows_for=registration[name]
        owners=set()
        for r in rows_for:
            if r['file']!='PyNativeModules.cs':owners.add(r['file'])
            for ty in r['lexical_factory_types']:
                if ty not in ('PyNativeModules','PyObject','PyType','PyNativeFunctions'):
                    owners.update(f for f in csharp if f==ty+'.cs' or f.startswith(ty+'.'))
        native[name]={'requests':edges,'registry_sites':rows_for,
            'lexical_factory_files_possible_import_edges':{p:csharp[p] for p in sorted(owners)},
            'dynamic_or_observable_module_risk_hint':name.split('.')[0] in dynamic_risk_modules}
    result={'name':ident,'pypi':row['pypi'],'version':row['version'],'locked_archive_sha256':digest,'entry_sha256':sha(entryfile),
            'modules':modules,'native_registry_source_candidates':native,'unknown_imports':unknown,
            'scope':'locked source lexical resolver model, AST occurrence inventory, C# lexical possible edges only; no compiled graph, dynamic closure, execution or feature admission'}
    dump(ident,result);results[ident]=result
    counts={module:{'bytes':m['bytes'],'imports':len(m['imports']),'risk':len(m['risk_occurrences']),
        'aliases':len(m['plain_alias_candidates']),'dynamic_calls':len(m['non_name_or_attr_calls']),'callbacks':len(m['parameter_call_candidates'])} for module,m in modules.items()}
    print('CLOSED_GRAPH_SOURCE',ident,json.dumps({'source_count':len(modules),'raw_bytes':sum(m['bytes'] for m in modules.values()),
            'locked_sha':digest,'modules':counts,'native_modules':{k:{'sites':v['registry_sites'],'refs':v['requests'],
            'possible_import_edges':{p:x for p,x in v['lexical_factory_files_possible_import_edges'].items() if x['literal_module_imports'] or x['nonliteral_or_unparsed_module_imports']}}
            for k,v in native.items()},'unknown_imports':unknown},ensure_ascii=False),flush=True)
    for mod,m in modules.items():
        if m['risk_occurrences'] or m['parameter_call_candidates'] or m['non_name_or_attr_calls']:
            print('CLOSED_GRAPH_RISKS',ident,mod,json.dumps({'risk':m['risk_occurrences'][:20],
                'param_calls':m['parameter_call_candidates'][:8],'dynamic_calls':m['non_name_or_attr_calls'][:8]},ensure_ascii=False),flush=True)
dump('overall',{'projects':list(results),'scope':'only exact source inventory; no native runs or product changes'})
print('CLOSED_GRAPH_RECEIPTS',receipts)
