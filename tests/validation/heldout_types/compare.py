# 固定双臂、两组真实完整输入。交错冷进程，采累计托管分配，不测耗时/RSS。
import hashlib,json,os,pathlib,shutil,statistics,subprocess as sp,sys,tempfile,tomllib
from types import SimpleNamespace
P=pathlib.Path;ws=P(os.environ['GITHUB_WORKSPACE']);products={'A':ws/'stock','B':ws/'candidate'};root=products['A'];sys.path.insert(0,str(root/'tests'))
from run_projects_onefile import audit_sources,load_inputs,source_dirs,verified_native
_,projects=load_inputs(root);pkgs=root/'third_party/projects';base=P(os.environ['RUNNER_TEMP'])/'full-holdout-pair';base.mkdir();env={k:v for k,v in os.environ.items() if not k.startswith(('RYUPY_','DOTNET_EventPipe','DOTNET_EnableEventPipe'))}
sha=lambda b:hashlib.sha256(b).hexdigest()
def run(cmd,cwd,e=None,oracle=None,timeout=400):
    r=sp.run(cmd,cwd=cwd,env=e or env,capture_output=True,timeout=timeout)
    if oracle is None:assert r.returncode==0,(cmd,r.stdout[-800:],r.stderr[-2200:])
    else:assert (r.returncode,r.stdout,r.stderr)==oracle,(cmd,r.returncode,len(r.stdout),r.stdout[-220:],r.stderr[-1800:],len(oracle[1]),oracle[1][-220:])
    return r
sources={'tomli':b'import tomli\nwith open("Cargo.lock", "rb") as stream:\n    print(tomli.load(stream))\n',
'tabulate':b'from tabulate import tabulate\nwith open("source-manifest.tsv", "r") as stream:\n    rows = [line.split("\\t") for line in stream.read().splitlines()]\nprint(tabulate(rows, headers=["file", "bytes", "blob"], tablefmt="github"))\n'}
locks=(root/'Cargo.lock').read_bytes();assert len(locks)==36646 and sha(locks)=='a2986a20c470f67170296e72c3fc4a4c0eec02d22ddb4947ae4fedccb3ad63db' and len(tomllib.loads(locks.decode())['package'])==162
matrix=run(['git','ls-tree','-rl','HEAD','--','runtime/RyuPy.Runtime'],root).stdout.decode().splitlines();table=[]
for row in matrix:
    head,file=row.split('\t');mode,typ,blob,num=head.split()
    if typ=='blob' and file.endswith('.cs'):table.append('\t'.join([file,num,blob]))
assert len(table)>=500 and all('runtime/RyuPy.Runtime/' in line for line in table)
manifest=('\n'.join(table)+'\n').encode()
print('HOLDOUT_INPUTS',len(locks),sha(locks),len(table),len(manifest),sha(manifest),flush=True)
assert len(table)==586 and sha(manifest)=='e0b3f1842375ab1de653fbc1c358d065ab89308b7c1aa02dd578780c7459d2f7'
sources['escaped-long']=(ws/'harness/tests/validation/heldout_types/coordinates.py').read_bytes()
for k,f in [('lookbehind','tests/cases/regex_lookbehind/10_unicode_codepoints/entry.py'),('public-edges','tests/e2e/phase3/m3_5_regex_edges.py')]:
    sources[k]=(root/f).read_bytes();assert sources[k]==(products['B']/f).read_bytes()
records=[];errors=[]
for ident,raw in sources.items():
    try:
        tested=ident in ('tomli','tabulate');case=base/ident;case.mkdir();src=case/'sources';src.mkdir();cwd=case/'cwd';cwd.mkdir();incs=[];args=[]
        if tested:
            row=next(r for r in projects if r['id']==ident);locked=src/'locked';(locked/'_dist').mkdir(parents=True);pack=f"{row['pypi']}-{row['version']}";archive=pack+'.tar.gz';shutil.copytree(pkgs/pack,locked/pack);shutil.copy2(pkgs/'_dist'/archive,locked/'_dist'/archive);audit_sources(root,locked,[row]);incs=source_dirs([row],locked);args=[v for inc in incs for v in ('-I',str(inc))]
        if ident=='tomli':(cwd/'Cargo.lock').write_bytes(locks)
        if ident=='tabulate':(cwd/'source-manifest.tsv').write_bytes(manifest)
        entry=src/'entry.py';entry.write_bytes(raw);cp=run([sys.executable,'-BS',entry],cwd,dict(env,PYTHONPATH=os.pathsep.join(incs)));oracle=(0,cp.stdout,cp.stderr);assert cp.stdout and not cp.stderr
        if ident=='tomli':assert cp.stdout==(repr(tomllib.loads(locks.decode()))+'\n').encode()
        if ident=='tabulate':assert len(cp.stdout.splitlines())==len(table)+2 and all(line.split('\t')[2].encode() in cp.stdout for line in table)
        targets={};dig={}
        for arm in 'AB':
            cli=products[arm]/'target/release/ryupy';cache=case/('cache-'+arm);cache.mkdir()
            for mode in ('jit','aot'):
                out=src/(arm+'-'+mode);built=run([cli,'--native','build',entry,'-o',out,*args,*(['--aot'] if mode=='aot' else [])],cwd,dict(env,XDG_CACHE_HOME=str(cache)))
                dist=out/'entry.dist' if mode=='aot' else out;exe=verified_native(out,SimpleNamespace(name='entry'),built.stderr) if mode=='aot' else dist/'entry'
                assert exe.read_bytes()[:4]==b'\x7fELF' and not any(p.name=='cpython-provider.json' or p.name.startswith('libpython') for p in dist.rglob('*'))
                if mode=='aot':assert any(b'RyuPy.Runtime.dll' in p.read_bytes() and b'entry.dll' in p.read_bytes() for p in out.rglob('*.ilc.rsp'))
                moved=case/(arm+'-'+mode);shutil.copytree(dist,moved);targets[arm,mode]=moved/exe.relative_to(dist);dig[arm+mode]=sha((moved/exe.relative_to(dist)).read_bytes())
                if mode=='jit':dig[arm+'-RT']=sha((moved/'internal/RyuPy.Runtime.dll').read_bytes())
        shutil.rmtree(src);assert not src.exists()
        rec={'id':ident,'entry':sha(raw),'exes':dig,'oracle':sha(cp.stdout),'len':len(cp.stdout)}
        for mode in ('jit','aot'):
            clean={'PATH':'','HOME':str(cwd),'TMPDIR':str(cwd),'LC_ALL':'C.UTF-8'}
            if mode=='jit':clean['DOTNET_ROOT']=str(P(shutil.which('dotnet')).resolve().parent)
            for arm in 'AB':run([targets[arm,mode]],cwd,clean,oracle)
            if tested:
                vals={'A':[],'B':[]}
                for i,arm in enumerate('ABBABAABABBABAAB'):
                    stat=case/f'{mode}-{i}.json';run([targets[arm,mode]],cwd,dict(clean,RYUPY_STATS=str(stat)),oracle);v=json.loads(stat.read_bytes());assert v['alloc_bytes']>0 and (v['jit_methods']==0 if mode=='aot' else v['jit_methods']>0);vals[arm].append(v['alloc_bytes'])
                a,b=map(lambda k:statistics.median(vals[k]),'AB');delta=a-b;spread=max(max(xs)-min(xs) for xs in vals.values()); rec[mode]=dict(whole_B=vals,delta_B=delta,fraction=delta/a,material=delta>=131072 and delta/a>=.05 and spread<=max(8192,.05*delta))
        print('REGEX_IDENT_PAIR',json.dumps(rec,sort_keys=True),flush=True);records.append(rec)
    except Exception as exc:
        import traceback;traceback.print_exc();errors.append((ident,repr(exc)));print('REGEX_IDENT_FRONTIER',ident,repr(exc),flush=True)
assert not errors and len(records)==5,errors
assert all(r['aot']['material'] for r in records if r['id'] in ('tomli','tabulate'))
print('REGEX_IDENT_GATE two whole applications; direct precise managed allocation only; no wall, CPU or RSS',flush=True)
