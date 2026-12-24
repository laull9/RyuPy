"""Read exact locked sources and AST branch context; no runtime/closure proof."""
import ast,hashlib,json,os,pathlib,sys
from urllib.parse import urlparse
P=pathlib.Path;root=P.cwd();sys.path.insert(0,str(root/'tests'))
from project_gate_contract import audit_sources,load_inputs
from run_projects_baseline import source_dirs
import fetch_projects
work=P(os.environ['RUNNER_TEMP'])/'multigraph-context';work.mkdir()
receipts=work/'receipts';receipts.mkdir()
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def dump(name,data):(receipts/(name+'.json')).write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n')
_,rows=load_inputs(root);locks={}
for line in (root/'tests/projects/lock.tsv').read_text().splitlines():
    if line and not line.startswith('#'):
        n,v,file,digest,url=line.split('\t');locks[n,v]=(file,digest,url)
for ident in ('wcwidth','tomli'):
    row,=[r for r in rows if r['id']==ident]
    locked=work/ident;dist=locked/'_dist';dist.mkdir(parents=True)
    name,version=row['pypi'],row['version'];filename,digest,url=locks[name,version]
    assert row['deps']=='-' and urlparse(url).hostname=='files.pythonhosted.org'
    archive=dist/filename;assert fetch_projects.download(url,archive)==digest
    fetch_projects.extract(archive,locked/(name+'-'+version));audit_sources(root,locked,[row])
    roots=[P(p) for p in source_dirs([row],locked)];assert len(roots)==1
    selected=['wcwidth/wcwidth.py'] if ident=='wcwidth' else ['tomli/_parser.py','tomli/_re.py']
    for rel in selected:
        path=roots[0]/rel;text=path.read_text();tree=ast.parse(text);parents={}
        for node in ast.walk(tree):
            for field,value in ast.iter_fields(node):
                if isinstance(value,ast.AST):parents[value]=(node,field)
                elif isinstance(value,list):
                    for child in value:
                        if isinstance(child,ast.AST):parents[child]=(node,field)
        def context(n):
            a=[]
            while n in parents:
                n,field=parents[n]
                if isinstance(n,ast.If):a.append({'kind':'If','line':n.lineno,'child':field,'test':ast.unparse(n.test)})
                elif isinstance(n,ast.Try):a.append({'kind':'Try','line':n.lineno,'child':field})
                elif isinstance(n,ast.ExceptHandler):a.append({'kind':'Except','line':n.lineno,'child':field,'type':ast.unparse(n.type) if n.type else None})
                elif isinstance(n,ast.FunctionDef):a.append({'kind':'Function','line':n.lineno,'name':n.name,'child':field})
            return a
        found=[]
        for node in ast.walk(tree):
            if isinstance(node,ast.ImportFrom) and (node.module or '') in {'backports.functools_lru_cache','functools'}:
                found.append({'kind':'import','line':node.lineno,'source':ast.unparse(node),'context':context(node)})
            if isinstance(node,ast.Assign) and any(isinstance(n,ast.Name) and n.id=='_PY3' for n in node.targets):
                found.append({'kind':'guard_binding','line':node.lineno,'source':ast.unparse(node),'context':context(node)})
            if isinstance(node,ast.Attribute) and node.attr in {'version_info','environ'}:
                found.append({'kind':'external_read','line':node.lineno,'source':ast.unparse(node),'context':context(node)})
            if isinstance(node,ast.FunctionDef):
                defaults=[ast.unparse(v) for v in node.args.defaults+list(n for n in node.args.kw_defaults if n is not None)]
                if defaults or node.decorator_list:
                    found.append({'kind':'definition','line':node.lineno,'name':node.name,'args':ast.unparse(node.args),'decorators':[ast.unparse(v) for v in node.decorator_list],'context':context(node)})
            if isinstance(node,ast.Call) and any(isinstance(t,ast.Name) and t.id=='parse_float' for t in ast.walk(node)):
                found.append({'kind':'callback_or_transfer','line':node.lineno,'source':ast.unparse(node)[:240],'context':context(node)})
        result={'archive_sha256':digest,'source_sha256':sha(path),'source':rel,'findings':sorted(found,key=lambda x:(x['line'],x['kind']))}
        print('SOURCE_CONTEXT',ident,json.dumps(result,ensure_ascii=False),flush=True)
        dump(rel.replace('/','_'),result)
print('SOURCE_CONTEXT_ONLY', 'no_execution=true','no_branch_pruning=true')
