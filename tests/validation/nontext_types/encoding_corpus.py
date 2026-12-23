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
import io,urllib.request,zipfile
from urllib.parse import urlparse
file='matplotlib-3.9.4-cp312-cp312-manylinux_2_17_x86_64.manylinux2014_x86_64.whl';whash='173ac3748acaac21afcc3fa1633924609ba1b87749006bc25051c52c422a5d00'
with urllib.request.urlopen('https://pypi.org/pypi/matplotlib/3.9.4/json',timeout=35) as f:meta=json.load(f)
asset,=[r for r in meta['urls'] if r['filename']==file]; assert asset['digests']['sha256']==whash and 8_000_000<asset['size']<9_000_000 and urlparse(asset['url']).hostname=='files.pythonhosted.org'
with urllib.request.urlopen(asset['url'],timeout=55) as f:raw=f.read(asset['size']+1)
assert len(raw)==asset['size'] and sha(raw)==whash
case=scratch/'binary-corpus';case.mkdir();cwd=case/'input';cwd.mkdir();source=case/'source';source.mkdir()
from collections import Counter
items=[];ext=Counter();n=0
with zipfile.ZipFile(io.BytesIO(raw)) as zf:
    infos=sorted((x for x in zf.infolist() if not x.is_dir()),key=lambda q:q.filename)
    assert 300<len(infos)<3000 and len({x.filename for x in infos})==len(infos) and sum(x.file_size for x in infos)<100_000_000
    for i,it in enumerate(infos):
        name=it.filename;pp=pathlib.PurePosixPath(name);assert not pp.is_absolute() and '..' not in pp.parts and not any(c in name for c in ('\t','\n','\\','\0'))
        # 保留名称和扩展名语义，但打散包结构，关闭语料的模块导入可能；不安装、不执行 wheel。
        dest=cwd/'files'/str(i)/pp.name;dest.parent.mkdir(parents=True);d=zf.read(it);assert len(d)==it.file_size
        dest.write_bytes(d);ext[pp.suffix.lower()]+=1;n+=len(d);items.append((name,str(dest.relative_to(cwd))))
assert ext['.so']>=2 and ext['.ttf']>=2 and ext['.png']>=2 and ext['.py']>=100,ext
manifest=''.join(name+'\t'+loc+'\n' for name,loc in items).encode();(cwd/'files.tsv').write_bytes(manifest)
print('ENCODING_CORPUS_WHEEL',file,whash,'all-members',len(items),'logical',n,'manifest',sha(manifest),dict(ext.most_common(12)),flush=True)
row=next(v for v in projects if v['id']=='chardet');locked=source/'locked';(locked/'_dist').mkdir(parents=True)
pack=f"{row['pypi']}-{row['version']}";archive=pack+'.tar.gz';shutil.copytree(pkgs/pack,locked/pack);shutil.copy2(pkgs/'_dist'/archive,locked/'_dist'/archive)
audit_sources(root,locked,[row]);incs=source_dirs([row],locked);args=[a for inc in incs for a in ('-I',str(inc))]
entry=source/'entry.py';entry.write_bytes((harness/'encoding_fingerprints.py').read_bytes())
cp=run([sys.executable,'-BS',entry],cwd,dict(env,PYTHONPATH=os.pathsep.join(incs)));oracle=(0,cp.stdout,cp.stderr);assert not cp.stderr
members=cp.stdout.decode().splitlines();assert len(members)==len(items);freq=Counter()
import ast
for (name,_),rr in zip(items,members):
    rec=ast.literal_eval(rr.removeprefix(name+' '));assert sorted(rec)==['confidence','encoding','language'] and isinstance(rec['confidence'],(int,float))
    freq[str(rec['encoding'])]+=1
assert len(freq)>=5
print('ENCODING_CORPUS_ORACLE',sha(entry.read_bytes()),sha(cp.stdout),len(cp.stdout),dict(freq.most_common(10)),flush=True)
targets={}
for mode in ('jit','aot'):
    output=source/mode;cmd=[cli,'--native','build',entry,'-o',output,*args,*(['--aot'] if mode=='aot' else [])]
    b=sp.run(cmd,cwd=cwd,env=env,capture_output=True,timeout=650)
    if b.returncode:print('ENCODING_CORPUS_COMPILE_FRONTIER',mode,b.returncode,repr(b.stderr[-2800:]),flush=True);continue
    dist=output/'entry.dist' if mode=='aot' else output;exe=verified_native(output,SimpleNamespace(name='entry'),b.stderr) if mode=='aot' else dist/'entry'
    assert exe.read_bytes()[:4]==b'\x7fELF' and not any(p.name=='cpython-provider.json' or p.name.startswith('libpython') for p in dist.rglob('*'))
    if mode=='aot':assert any(b'RyuPy.Runtime.dll' in f.read_bytes() and b'entry.dll' in f.read_bytes() for f in output.rglob('*.ilc.rsp'))
    moved=case/('moved-'+mode);shutil.copytree(dist,moved);targets[mode]=moved/exe.relative_to(dist)
shutil.rmtree(source);assert not source.exists()
valid={}
for mode,target in targets.items():
    clean={'PATH':'','HOME':str(cwd),'TMPDIR':str(cwd),'LC_ALL':'C.UTF-8'}
    if mode=='jit':clean['DOTNET_ROOT']=str(P(shutil.which('dotnet')).resolve().parent)
    x=sp.run([target],cwd=cwd,env=clean,capture_output=True,timeout=420)
    if (x.returncode,x.stdout,x.stderr)==oracle:valid[mode]=(target,clean);continue
    actual=x.stdout.decode(errors='replace').splitlines();idx=next((i for i,(a,b) in enumerate(zip(members,actual)) if a!=b),min(len(members),len(actual)))
    print('ENCODING_CORPUS_RUN_FRONTIER',mode,x.returncode,'matched-prefix',idx,'total',len(members),'next-expected',members[idx:idx+1],'next-actual',actual[idx:idx+1],'stderr',repr(x.stderr[-3400:]),flush=True)
if set(valid)!={'jit','aot'}:
    print('ENCODING_CORPUS_NOT_QUALIFIED; no sampling or allocation conclusions',sorted(valid),flush=True)
    sys.exit(0)
for arg,typ in [('int','System.Int32[]'),('short','System.Int16[]')]:
    d=trace([cal,arg],scratch,env,scratch/(arg+'.nettrace'),(0,b'ok\n',b''),True)
    share=d['bins'].get(typ,0)/d['records'];assert d['records']>=300 and share>=.90,(typ,share,d)
    print('HOLDOUT_TRACE_CAL',typ,d['records'],d['bins'].get(typ,0),d['lost'],flush=True)
for mode,(target,clean) in valid.items():
    vals=[];recs=[]
    for i in range(3):
        stat=case/f'stats-{mode}-{i}';run([target],cwd,dict(clean,RYUPY_STATS=str(stat)),oracle,timeout=420);d=json.loads(stat.read_bytes());assert d['alloc_bytes']>0 and (d['jit_methods']==0 if mode=='aot' else d['jit_methods']>0);vals.append(d['alloc_bytes'])
        if d['alloc_bytes']<4_000_000_000:
            tr=trace([target],cwd,clean,case/f'{mode}-{i}.nettrace',oracle,mode=='jit')
            if tr:recs.append(tr)
    print('ENCODING_CORPUS_QUALIFIED',json.dumps(dict(mode=mode,all_files=len(members),oracle=sha(cp.stdout),managed_B=vals,ticks=[v['records'] for v in recs],lost=[v['lost'] for v in recs],types=[dict(sorted(v['bins'].items(),key=lambda kv:-kv[1])[:14]) for v in recs]),sort_keys=True),flush=True)
