"""Independent page diagnostic semantic preparation on exact original public Vega flight aggregation.
Never rescores 49261058714, no profiler, no RSS claim or artificial workload change on rejection.
"""
import hashlib,json,os,pathlib,platform,random,re,shutil,signal,statistics,stat,subprocess as sp,sys,tempfile,time
from urllib.parse import urlparse
P=pathlib.Path;root=P.cwd();harness=P(__file__).resolve().parent
sys.path.insert(0,str(root/'tests'));sys.path.insert(0,str(root/'tests/aot'))
from project_gate_contract import audit_sources,load_inputs
from run_projects_baseline import source_dirs
from manifest_verify import image_header
import fetch_projects
assert sys.platform=='linux' and platform.machine()=='x86_64' and __debug__
BASE='72aa23da344f6bd08b9663d7e0ab9a41af8a050b'
TREE='63eae2d82557fdced51babdcb36d82a52eae8639'
WORK=P(os.environ['WORKROOT']);top=WORK/'rss';top.mkdir()
OUT=WORK/'receipts';OUT.mkdir();H=lambda b:hashlib.sha256(b).hexdigest()
med=statistics.median
env={k:v for k,v in os.environ.items() if not k.startswith(('RYUPY_','DOTNET_EventPipe','PYTHONWARNINGS','PYTHONPATH'))}
env.update(PYTHONHASHSEED='0',PYTHON_COLORS='0',PYTHONDONTWRITEBYTECODE='1')
def invoke(cmd,cwd,e,limit=900):return sp.run(cmd,cwd=cwd,env=e,capture_output=True,timeout=limit)
def save(name,value):
    with (OUT/name).open('x',encoding='utf-8') as f:json.dump(value,f,indent=2,sort_keys=True)
def sha(p):return H(p.read_bytes())
def files(p):return {str(f.relative_to(p)):sha(f) for f in sorted(p.rglob('*')) if f.is_file()}
def receipt(r):return {'exit':r.returncode,'stdout_B':len(r.stdout),'stdout_sha':H(r.stdout),'stderr_B':len(r.stderr),'stderr_sha':H(r.stderr),'error':r.stderr.decode('utf-8','backslashreplace')[-1000:]}
def expect(r,output):assert (r.returncode,r.stdout,r.stderr)==(0,output,b''),receipt(r)
def git(p,*args):r=invoke(['git',*args],p,env,30);assert r.returncode==0;return r.stdout
assert git(root,'rev-parse','HEAD').strip().decode()==BASE and git(root,'rev-parse','HEAD^{tree}').strip().decode()==TREE
assert not git(root,'status','--porcelain','--untracked-files=no')
cpbins={'3.12.13':P(sys.executable).resolve(),'3.9.25':P(os.environ['CP39']).resolve()}
for ver,path in cpbins.items():
    r=invoke([path,'-IS','-c','import platform,sys; print(sys.implementation.name,platform.python_version())'],top,env,30)
    assert (r.returncode,r.stdout.strip().decode(),r.stderr)==(0,'cpython '+ver,b'')
cli=root/'target/release/ryupy';assert cli.is_file()
payload,=list((root/'target/release/build').glob('ryupy-driver-*/out/runtime_payload.rs'))
decl,=[x for x in payload.read_text(encoding='utf-8').splitlines() if x.startswith('("RyuPy.Runtime.dll", include_bytes!(')]
embedded_path=json.loads(decl.removeprefix('("RyuPy.Runtime.dll", include_bytes!(').removesuffix(')),'))
embedded=P(embedded_path)
assert embedded.resolve()==(payload.parent/'dotnet-artifacts/bin/RyuPy.CPython/release/RyuPy.Runtime.dll').resolve()
runtime_sha=sha(embedded)
# Exact independent original public Vega flight aggregation input.
ORIGINAL_URL='https://raw.githubusercontent.com/vega/vega-datasets/5cae8813f3a088da2345bd6426dacb3291f85324/data/flights-3m.csv'
import urllib.request
with urllib.request.urlopen(ORIGINAL_URL,timeout=90) as response:
    assert urlparse(response.geturl()).hostname=='raw.githubusercontent.com' and response.status==200
    data=response.read(5535531)
assert len(data)==5535530 and hashlib.sha1(f'blob {len(data)}\0'.encode()+data).hexdigest()=='127a45c70b757185826504f89222195ae2159c52'
assert H(data)=='f8d78857e2e74365f7d3df0582ce420b0e9fa096f416ccbd9074e0a2fcb03736'
assert data.startswith(b'date,delay,distance,origin,destination\n') and len(data.splitlines())==231084
frozen_lock={'url':ORIGINAL_URL,'commit':'5cae8813f3a088da2345bd6426dacb3291f85324','blob':'127a45c70b757185826504f89222195ae2159c52','sha256':H(data),'bytes':len(data),'flight_records':231083}
oracle_src=top/'oracle';oracle_src.mkdir();oracle_incs=[]
data_dir=top/'data';data_dir.mkdir();(data_dir/'flights.csv').write_bytes(data)
ORIGINAL='''with open("flights.csv","rb") as stream:
    raw=stream.read()
lines=iter(raw.decode("ascii").splitlines())
assert next(lines)=="date,delay,distance,origin,destination"
routes={}
total=0
for line in lines:
    date,delay,distance,origin,destination=line.split(",")
    delay=int(delay)
    distance=int(distance)
    key=(origin,destination)
    item=routes.get(key)
    if item is None:
        item=[0,0,0,0,delay,delay]
        routes[key]=item
    item[0]+=1
    item[1]+=delay
    item[2]+=distance
    if delay>0:
        item[3]+=1
    if delay>item[4]:
        item[4]=delay
    if delay<item[5]:
        item[5]=delay
    total+=1
assert total==231083
print(total,len(routes))
for route in sorted(routes):
    item=routes[route]
    print(route[0],route[1],item[0],item[1],item[2],item[3],item[4],item[5])
'''.encode('utf-8')
(oracle_src/'entry.py').write_bytes(ORIGINAL)
neutral=top/'neutral';neutral.mkdir();(neutral/'tmp').mkdir()
clean={'PATH':'','HOME':str(neutral),'TMPDIR':str(neutral/'tmp'),'TEMP':str(neutral/'tmp'),'TMP':str(neutral/'tmp'),'LC_ALL':'C.UTF-8','PYTHONUTF8':'1','PYTHONDONTWRITEBYTECODE':'1','PYTHONHASHSEED':'0','PYTHON_COLORS':'0'}
cp_env=dict(clean,PYTHONPATH=os.pathsep.join(map(str,oracle_incs)))
refs={}
for ver,cp in cpbins.items():
    r=invoke([cp,'-SB',oracle_src/'entry.py'],data_dir,cp_env)
    assert r.returncode==0 and r.stdout and r.stderr==b'',receipt(r)
    refs[ver]=r.stdout;print('FORMAL_COHORT_CP',ver,receipt(r),flush=True)
assert refs['3.9.25']==refs['3.12.13']
oracle=refs['3.12.13'];(OUT/'oracle.raw.stdout').write_bytes(oracle)
assert len(oracle)==22973 and H(oracle)=='9e1a1bcce2e48418aa7a9e0c84e7c1b2892a6ebac4fecc8d63b5d43e0b1cd893'
native_src=top/'native-source';shutil.copytree(oracle_src,native_src)
native_incs=[]
targets={}
for label in ('entry',):
    for mode in ('aot',):
        path=native_src/(label+'.py');out=native_src/(label+'-'+mode)
        args=[cli,'--native','build',path,'-o',out,*[x for p in native_incs for x in ('-I',p)]]
        if mode=='aot':args+=['--aot']
        p=invoke(args,native_src,env,1200);print('FORMAL_COHORT_BUILD',label,mode,receipt(p),flush=True);assert p.returncode==0
        dist=out/(label+'.dist') if mode=='aot' else out;exe=dist/label;assert exe.is_file()
        image_header(exe,'linux-x64');assert not any(p.name=='cpython-provider.json' or p.name.lower().startswith(('libpython','ryupy.cpython')) for p in dist.rglob('*'))
        if mode=='aot':
            assert not any(p.suffix in ('.py','.pyc','.pyd') for p in dist.rglob('*'))
            rsp,=out.rglob('*.ilc.rsp');runtime_paths=[]
            for line in rsp.read_text(encoding='utf-8-sig').splitlines():
                if line.strip().startswith('-r:'):
                    p=P(line.strip()[3:].strip('"'))
                    if p.name=='RyuPy.Runtime.dll':runtime_paths.append(p)
            runtime,=runtime_paths;assert (label+'.dll').encode() in rsp.read_bytes()
        else:runtime,=dist.rglob('RyuPy.Runtime.dll')
        assert sha(runtime)==runtime_sha
        relocated=top/('moved-'+label+'-'+mode);shutil.copytree(dist,relocated);targets[label,mode]=relocated/label
        print('FORMAL_COHORT_PRODUCT',label,mode,sha(exe),runtime_sha,flush=True)
shutil.rmtree(native_src);assert not native_src.exists()
aot_env=dict(clean,PYTHONHOME='/absent',DOTNET_ROOT='/absent')
jit_env=dict(clean,DOTNET_ROOT=str(P(shutil.which('dotnet')).resolve().parent))
for label in ('entry',):
    for mode in ('aot',):
        for n in ((1,) if label=='entry' else (1,2,3)):
            args=[] if label=='entry' else [str(n)]
            r=invoke([targets[label,mode],*args],data_dir,jit_env if mode=='jit' else aot_env)
            expect(r,oracle*n);print('FORMAL_COHORT_MOVED',label,mode,n,receipt(r),flush=True)
    # Independent loader audit, never part of a timed trial.
    r=invoke([targets[label,'aot'],*([] if label=='entry' else ['1'])],data_dir,dict(aot_env,LD_DEBUG='libs',LD_DEBUG_OUTPUT=str(top/('ld-'+label))))
    expect(r,oracle);ld=list(top.glob('ld-'+label+'.*'));assert ld and all(p.stat().st_size>0 for p in ld)
    assert not any(re.search(rb'libpython|RyuPy[.]CPython|libcoreclr|libhostfxr',p.read_bytes(),re.I) for p in ld)
frozen={'data':files(data_dir),'oracle':files(oracle_src),'products':{str(p.parent):files(p.parent) for p in targets.values()},'cli':sha(cli),'cpbins':{ver:sha(p) for ver,p in cpbins.items()},'runtime':runtime_sha}
def verify():
    assert git(root,'rev-parse','HEAD').strip().decode()==BASE and git(root,'rev-parse','HEAD^{tree}').strip().decode()==TREE
    assert not native_src.exists() and files(data_dir)==frozen['data'] and files(oracle_src)==frozen['oracle']
    assert all(files(P(p))==v for p,v in frozen['products'].items())
    assert sha(cli)==frozen['cli'] and all(sha(cpbins[v])==h for v,h in frozen['cpbins'].items())
save('identity.json',{'product':BASE,'tree':TREE,'fixed_natural_data':frozen_lock,'original_entry_sha':H(ORIGINAL),'oracle_sha':H(oracle),'oracle_B':len(oracle),'frozen':frozen,'primary':'CP3.12.13 versus native Linux directory AOT diagnostic, CP3.9.25 semantic only','actual_page_trials_not_yet_run':True})
print('FORMAL_COHORT_FIXED_INPUT',231083,H(data),H(ORIGINAL),H(oracle),flush=True)
# Safe shell values generated solely from our own scratch paths.
import shlex
values={
 'DATA_DIR':str(data_dir.resolve()),'ORACLE':str((OUT/'oracle.raw.stdout').resolve()),
 'CP_EXEC':str(cpbins['3.12.13']),'CP_ENTRY':str((oracle_src/'entry.py').resolve()),
 'CP_PATH':os.pathsep.join(map(str,oracle_incs)),
 'AOT_EXEC':str(targets['entry','aot'].resolve()),
 'CLEAN_HOME':str(neutral.resolve()),'CLEAN_TMP':str((neutral/'tmp').resolve()),
 'RSS_TOP':str(top.resolve()),'RSS_RECEIPTS':str(OUT.resolve())
}
(WORK/'rss-plan.sh').write_text(''.join(f'{k}={shlex.quote(v)}\n' for k,v in values.items()),encoding='utf-8')
print("ACTUAL_RSS_SEMANTIC_PRECONDITIONS_COMPLETE",H(oracle),len(oracle),runtime_sha,flush=True)
