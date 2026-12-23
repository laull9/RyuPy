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
def build_tool(name,pkg):
    src=scratch/name;src.mkdir();(src/'Program.cs').write_bytes((harness/(name+'.cs')).read_bytes())
    ref='<ItemGroup><PackageReference Include="Microsoft.Diagnostics.Tracing.TraceEvent" Version="[3.1.21]"/></ItemGroup>' if pkg else ''
    (src/(name+'.csproj')).write_text('<Project Sdk="Microsoft.NET.Sdk"><PropertyGroup><TargetFramework>net10.0</TargetFramework><OutputType>Exe</OutputType><ImplicitUsings>enable</ImplicitUsings></PropertyGroup>'+ref+'</Project>')
    run(['dotnet','build','-c','Release','-o','bin-out'],src)
    if pkg:
        assets=json.loads((src/'obj/project.assets.json').read_bytes())['libraries']; key='Microsoft.Diagnostics.Tracing.TraceEvent/3.1.21'
        assert key in assets and assets[key]['sha512'];print('HOLDOUT_TRACE_PARSER',key,assets[key]['sha512'],flush=True)
    return src/'bin-out'/name
parser=build_tool('TraceRead',True);cal=build_tool('TypedCalibration',False)
def trace(cmd,cwd,e,output,oracle,required):
    tr=dict(e,DOTNET_EnableEventPipe='1',DOTNET_EventPipeConfig='Microsoft-Windows-DotNETRuntime:0x1:5',DOTNET_EventPipeOutputPath=str(output),DOTNET_EventPipeCircularMB='64')
    run(cmd,cwd,tr,oracle)
    if not output.exists():
        if required: raise AssertionError(('missing EventPipe',cmd[0]))
        return None
    size=output.stat().st_size
    if not size and not required: return None
    rec=json.loads(run([parser,output],scratch).stdout);output.unlink()
    assert rec['lost']==0,(cmd[0],rec)
    if not rec['records'] and not required: return None
    assert rec['records']>0 and rec['pids']==1,(cmd[0],rec)
    if required:assert rec['empty']==0,(cmd[0],rec)
    elif rec['empty']:print('HOLDOUT_UNNAMED_AOT_TICKS',rec['empty'],rec['records'],'unattributed; no cross-process TypeID assumptions',flush=True)
    return rec
for arg,typ in [('int','System.Int32[]'),('short','System.Int16[]')]:
    d=trace([cal,arg],scratch,env,scratch/(arg+'.nettrace'),(0,b'ok\n',b''),True)
    share=d['bins'].get(typ,0)/d['records'];assert d['records']>=300 and share>=.90,(typ,share,d)
    print('HOLDOUT_TRACE_CAL',typ,d['records'],d['bins'].get(typ,0),d['lost'],flush=True)
sources={'tomli':b'import tomli\nwith open("Cargo.lock", "rb") as stream:\n    print(tomli.load(stream))\n',
'tabulate':b'from tabulate import tabulate\nwith open("source-manifest.tsv", "r") as stream:\n    rows = [line.split("\\t") for line in stream.read().splitlines()]\nprint(tabulate(rows, headers=["file", "bytes", "blob"], tablefmt="github"))\n'}
locks=(root/'Cargo.lock').read_bytes();assert len(locks)==36646 and sha(locks)=='a2986a20c470f67170296e72c3fc4a4c0eec02d22ddb4947ae4fedccb3ad63db' and len(tomllib.loads(locks.decode())['package'])==162
matrix=run(['git','ls-tree','-rl','HEAD','--','runtime/RyuPy.Runtime']).stdout.decode().splitlines();table=[]
for row in matrix:
    head,file=row.split('\t');mode,typ,blob,num=head.split()
    if typ=='blob' and file.endswith('.cs'):table.append('\t'.join([file,num,blob]))
assert len(table)>=500 and all('runtime/RyuPy.Runtime/' in line for line in table)
manifest=('\n'.join(table)+'\n').encode()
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
            alloc=[];recs=[]
            for i in range(3):
                stat=case/f'alloc-{mode}-{i}';run([target],cwd,dict(clean,RYUPY_STATS=str(stat)),oracle);data=json.loads(stat.read_bytes())
                assert data['alloc_bytes']>0 and (data['jit_methods']==0 if mode=='aot' else data['jit_methods']>0);alloc.append(data['alloc_bytes'])
                d=trace([target],cwd,clean,case/f'{mode}-{i}.nettrace',oracle,mode=='jit')
                if d: recs.append(d)
            lists=[dict(sorted(x['bins'].items(),key=lambda kv:-kv[1])[:10]) for x in recs]
            print('HOLDOUT_APP',json.dumps(dict(id=ident,mode=mode,entry=sha(entrybytes),native=sha(target.read_bytes()),output=sha(cp.stdout),stdout_B=len(cp.stdout),managed_B=alloc,ticks=[x['records'] for x in recs],sampled_types=lists,span=[x['span'] for x in recs],lost=[x['lost'] for x in recs],unnamed=[x['empty'] for x in recs]),sort_keys=True),flush=True)
            if mode=='jit':assert len(recs)==3
        good.append(ident)
    except Exception as exc:
        import traceback;traceback.print_exc();bad.append((ident,repr(exc)));print('HOLDOUT_FRONTIER',ident,repr(exc),flush=True)
assert set(good)==set(sources),(good,bad)
