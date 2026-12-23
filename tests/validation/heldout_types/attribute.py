# 真实数据执行期分配：GC tick 类型是采样线索，绝不作为精确字节、寿命或速度。
import hashlib,json,os,pathlib,re,shutil,statistics,subprocess as sp,sys,tempfile,tomllib
from types import SimpleNamespace
P=pathlib.Path;root=P.cwd();sys.path.insert(0,str(root/'tests'))
from run_projects_onefile import audit_sources,load_inputs,source_dirs,verified_native
_,projects=load_inputs(root);pkgs=root/'third_party/projects';scratch=P(os.environ['RUNNER_TEMP'])/'hot-object-holdout';scratch.mkdir()
cli=root/'target/release/ryupy'; harness=P(__file__).resolve().parent
env={k:v for k,v in os.environ.items() if not k.startswith(('RYUPY_','DOTNET_EventPipe','DOTNET_EnableEventPipe'))}
def run(cmd,cwd= None,e=None,oracle=None,timeout=360):
    r=sp.run(cmd,cwd=cwd or root,env=e or env,capture_output=True,timeout=timeout)
    if oracle is None: assert r.returncode==0,(cmd,r.stdout[-1500:],r.stderr[-1900:])
    else: assert (r.returncode,r.stdout,r.stderr)==oracle,(cmd,r.returncode,len(r.stdout),r.stdout[:120],r.stderr[-1500:],len(oracle[1]),oracle[1][:120])
    return r
sha=lambda b:hashlib.sha256(b).hexdigest()
sources={'tomli':b'import tomli\nwith open("Cargo.lock", "rb") as stream:\n    print(tomli.load(stream))\n',
'tabulate':b'from tabulate import tabulate\nwith open("source-manifest.tsv", "r") as stream:\n    rows = [line.split("\\t") for line in stream.read().splitlines()]\nprint(tabulate(rows, headers=["file", "bytes", "blob"], tablefmt="github"))\n'}
locks=(root/'Cargo.lock').read_bytes();assert len(locks)==36646 and sha(locks)=='a2986a20c470f67170296e72c3fc4a4c0eec02d22ddb4947ae4fedccb3ad63db' and len(tomllib.loads(locks.decode())['package'])==162
matrix=run(['git','ls-tree','-rl','3467c364d6c8ac95401cde2a50c7626f25a19406','--','runtime/RyuPy.Runtime']).stdout.decode().splitlines();table=[]
for row in matrix:
    head,file=row.split('\t');mode,typ,blob,num=head.split()
    if typ=='blob' and file.endswith('.cs'):table.append('\t'.join([file,num,blob]))
assert len(table)>=500 and all('runtime/RyuPy.Runtime/' in line for line in table)
manifest=('\n'.join(table)+'\n').encode()
assert len(table)==586 and sha(manifest)=='e0b3f1842375ab1de653fbc1c358d065ab89308b7c1aa02dd578780c7459d2f7'
print('HOLDOUT_INPUTS',len(locks),sha(locks),len(table),len(manifest),sha(manifest),flush=True)
good=[];bad=[]
for ident,entrybytes in sources.items():
    try:
        row=next(r for r in projects if r['id']==ident);case=scratch/('case-'+ident);case.mkdir();src=case/'src';src.mkdir();locked=src/'locked';(locked/'_dist').mkdir(parents=True)
        pack=f"{row['pypi']}-{row['version']}";tar=pack+'.tar.gz';shutil.copytree(pkgs/pack,locked/pack);shutil.copy2(pkgs/'_dist'/tar,locked/'_dist'/tar);audit_sources(root,locked,[row]);incs=source_dirs([row],locked);incargs=[v for inc in incs for v in ('-I',str(inc))]
        entry=src/'entry.py';entry.write_bytes(entrybytes);cwd=case/'inputs';cwd.mkdir()
        if ident=='tomli':(cwd/'Cargo.lock').write_bytes(locks)
        else:(cwd/'source-manifest.tsv').write_bytes(manifest)
        cp=run([sys.executable,'-BS',entry],cwd,dict(env,PYTHONPATH=os.pathsep.join(incs)))
        oracle=(0,cp.stdout,cp.stderr);assert not cp.stderr
        if ident=='tomli': assert cp.stdout==(repr(tomllib.loads(locks.decode()))+'\n').encode() and len(cp.stdout)==35601
        else: assert len(cp.stdout.splitlines())==len(table)+2 and all(line.split('\t')[2].encode() in cp.stdout for line in table)
        targets={}
        for mode in ('jit','aot'):
            output=src/mode;command=[cli,'--native','build',entry,'-o',output,*incargs];command+=['--aot'] if mode=='aot' else []
            built=run(command,src);dist=output/'entry.dist' if mode=='aot' else output;exe=verified_native(output,SimpleNamespace(name='entry'),built.stderr) if mode=='aot' else dist/'entry'
            assert exe.is_file(),(mode,str(exe),sorted(str(p.relative_to(output)) for p in output.rglob('*'))[:35],built.stderr[-1000:]);assert exe.read_bytes()[:4]==b'\x7fELF' and not any(p.name=='cpython-provider.json' or p.name.startswith('libpython') for p in dist.rglob('*'))
            if mode=='aot':assert any(b'RyuPy.Runtime.dll' in p.read_bytes() and b'entry.dll' in p.read_bytes() for p in output.rglob('*.ilc.rsp'))
            move=case/('moved-'+mode);shutil.copytree(dist,move);targets[mode]=move/exe.relative_to(dist)
        shutil.rmtree(src);assert not src.exists()
        for mode,target in targets.items():
            clean={'PATH':'','LC_ALL':'C.UTF-8','TMPDIR':str(cwd),'HOME':str(cwd)}
            if mode=='jit':clean['DOTNET_ROOT']=str(P(shutil.which('dotnet')).resolve().parent)
            alloc=[];rows=[]
            for i in range(3):
                stat=case/f'alloc-{mode}-{i}'; metrics=case/f'metrics-{mode}-{i}'
                run([target],cwd,dict(clean,RYUPY_STATS=str(stat),RYUPY_TEST_REGEX_ALLOC_PHASE=str(metrics)),oracle)
                data=json.loads(stat.read_bytes());assert data['alloc_bytes']>0 and (data['jit_methods']==0 if mode=='aot' else data['jit_methods']>0)
                v=[int(x) for x in metrics.read_text().strip().split(',')];assert len(v)==14 and 0<=v[6]<=v[3]<=v[1] and 0<=v[2]<=v[0] and v[-1]==0,(ident,mode,v)
                alloc.append(data['alloc_bytes']);rows.append(v)
            print('HOLDOUT_REGEX',json.dumps(dict(id=ident,mode=mode,entry=sha(entrybytes),native=sha(target.read_bytes()),output=sha(cp.stdout),stdout_B=len(cp.stdout),managed_B=alloc,metrics=rows),sort_keys=True),flush=True)
        good.append(ident)
    except Exception as exc:
        import traceback;traceback.print_exc();bad.append((ident,repr(exc)));print('HOLDOUT_FRONTIER',ident,repr(exc),flush=True)
assert set(good)==set(sources),(good,bad)
