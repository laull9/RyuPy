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
import urllib.request
expected={'sortedcontainers':None,'qr':None}; receipts={}; results={}
origin="720f62bddb7226106071d4728c292cb1df519ceb"
for ident in ('sortedcontainers','qr'):
    row=next((r for r in projects if r['id']==ident),None);case=scratch/('admission-'+ident);case.mkdir();src=case/'sources';src.mkdir();cwd=case/'empty';cwd.mkdir();entry=src/'entry.py';incs=[]
    if ident=='sortedcontainers':
        locked=src/'locked';(locked/'_dist').mkdir(parents=True);pack=f"{row['pypi']}-{row['version']}";archive=pack+'.tar.gz';shutil.copytree(pkgs/pack,locked/pack);shutil.copy2(pkgs/'_dist'/archive,locked/'_dist'/archive);audit_sources(root,locked,[row]);incs=source_dirs([row],locked);entry.write_bytes((harness/'sorted_events.py').read_bytes())
    else:
        incs=[str(src)]
        for leaf,expectedlen,blob,path in [('qrcodegen.py',39337,'5d84c39ef49cc92b60f029e53ca7d158b9f7da19',src/'qrcodegen.py'),('qrcodegen-demo.py',8523,'e557884f259493c031755b8117498126f79e2886',entry)]:
            url='https://raw.githubusercontent.com/nayuki/QR-Code-generator/'+origin+'/python/'+leaf
            with urllib.request.urlopen(url,timeout=45) as resp: data=resp.read(expectedlen+1)
            assert len(data)==expectedlen and hashlib.sha1(f'blob {len(data)}\0'.encode()+data).hexdigest()==blob
            path.write_bytes(data);print('NONTEXT_PIN',origin,leaf,blob,sha(data),flush=True)
    args=[v for inc in incs for v in ('-I',str(inc))];cp=run([sys.executable,'-BS',entry],cwd,dict(env,PYTHONPATH=os.pathsep.join(incs)));oracle=(0,cp.stdout,cp.stderr);assert cp.stdout and not cp.stderr
    if ident=='sortedcontainers':
        ref={i*131%4096:i for i in range(4096)}
        for t in range(1000,1010):del ref[t]
        times=sorted(ref);vals=sorted(ref.values());expect=(f'{len(ref)} {len(ref)} {len(ref)}\n{times[1990]} {times[1991]} {times[2990]}\n{vals[0]} {vals[-1]}\n{sum(vals)}\n').encode();assert cp.stdout==expect
    else: assert len(cp.stdout)==221623 and b'<svg xmlns="http://www.w3.org/2000/svg"' in cp.stdout
    print('NONTEXT_ORACLE',ident,sha(entry.read_bytes()),sha(cp.stdout),len(cp.stdout),flush=True)
    targets={};results[ident]={}
    for mode in ('jit','aot'):
        output=src/mode;cmd=[cli,'--native','build',entry,'-o',output,*args,*(['--aot'] if mode=='aot' else [])]
        build=sp.run(cmd,cwd=cwd,env=env,capture_output=True,timeout=420)
        if build.returncode:
            stderr=build.stderr.decode(errors='replace')
            print('NONTEXT_BUILD_FRONTIER',ident,mode,build.returncode,repr(stderr[-4200:]),flush=True);results[ident][mode]='compile frontier';continue
        dist=output/'entry.dist' if mode=='aot' else output;exe=verified_native(output,SimpleNamespace(name='entry'),build.stderr) if mode=='aot' else dist/'entry'
        assert exe.read_bytes()[:4]==b'\x7fELF' and not any(p.name=='cpython-provider.json' or p.name.startswith('libpython') for p in dist.rglob('*'))
        if mode=='aot':assert any(b'RyuPy.Runtime.dll' in f.read_bytes() and b'entry.dll' in f.read_bytes() for f in output.rglob('*.ilc.rsp'))
        moved=case/('moved-'+mode);shutil.copytree(dist,moved);targets[mode]=moved/exe.relative_to(dist)
    shutil.rmtree(src);assert not src.exists()
    for mode,target in targets.items():
        clean={'PATH':'','LC_ALL':'C.UTF-8','TMPDIR':str(cwd),'HOME':str(cwd)}
        if mode=='jit':clean['DOTNET_ROOT']=str(P(shutil.which('dotnet')).resolve().parent)
        quick=sp.run([target],cwd=cwd,env=clean,capture_output=True,timeout=360)
        if (quick.returncode,quick.stdout,quick.stderr)!=oracle:
            print('NONTEXT_RUN_FRONTIER',ident,mode,quick.returncode,'stdout_B',len(quick.stdout),sha(quick.stdout),'stderr',repr(quick.stderr[-3500:]),flush=True);results[ident][mode]='runtime frontier';continue
        vals=[];rs=[]
        for i in range(3):
            stat=case/f'stats-{mode}-{i}';run([target],cwd,dict(clean,RYUPY_STATS=str(stat)),oracle);d=json.loads(stat.read_bytes());assert d['alloc_bytes']>0 and (d['jit_methods']==0 if mode=='aot' else d['jit_methods']>0);vals.append(d['alloc_bytes'])
            tr=trace([target],cwd,clean,case/f'{mode}-{i}.nettrace',oracle,mode=='jit')
            if tr:rs.append(tr)
        print('NONTEXT_APP',json.dumps(dict(id=ident,mode=mode,output=sha(cp.stdout),managed_B=vals,ticks=[x['records'] for x in rs],lost=[x['lost'] for x in rs],sampled_types=[dict(sorted(x['bins'].items(),key=lambda kv:-kv[1])[:13]) for x in rs],unnamed=[x['empty'] for x in rs]),sort_keys=True),flush=True);results[ident][mode]='accepted'
print('NONTEXT_OUTCOME',json.dumps(results,sort_keys=True),flush=True)
assert results['sortedcontainers']==dict(jit='accepted',aot='accepted'),results
