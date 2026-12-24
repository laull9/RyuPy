"""Independent RSS semantic preparation on exact frozen natural public GitHub activity ranking.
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
lock={}
for line in (root/'tests/projects/lock.tsv').read_text(encoding='utf-8').splitlines():
    if line and not line.startswith('#'):
        name,ver,filename,digest,url=line.split('\t');lock[name,ver]=(filename,digest,url)
filename,digest,url=lock['sortedcontainers','2.4.0']
assert digest=='25caa5a06cc30b6b83d11423433f65d1f9d76c4c6a0c90e3379eaa43b9bfdb88' and filename=='sortedcontainers-2.4.0.tar.gz' and urlparse(url).hostname=='files.pythonhosted.org'
_,rows=load_inputs(root);row,=[r for r in rows if r['id']=='sortedcontainers']
oracle_src=top/'oracle';oracle_src.mkdir();locked=oracle_src/'locked';(locked/'_dist').mkdir(parents=True)
archive=locked/'_dist'/filename
assert fetch_projects.download(url,archive)==digest
fetch_projects.extract(archive,locked/'sortedcontainers-2.4.0');audit_sources(root,locked,[row])
oracle_incs=source_dirs([row],locked)
# Exact non-timing freeze of the complete predetermined historical hour.
frozen_lock=json.loads((harness/'dataset-lock.json').read_text(encoding='utf-8'))
actual_lock_dir=P(os.environ['GH_ARCHIVE_LOCK_DIR'])
assert json.loads((actual_lock_dir/'dataset-lock.json').read_text(encoding='utf-8'))==frozen_lock
assert frozen_lock['timing_performed'] is False and frozen_lock['records']==280408 and frozen_lock['distinct_repo_ids']==120976
assert frozen_lock['archive_sha256']=='c9b23da11fc00197586e0bf6f72aec425abdc201a8fedccee676bd670e427f2d'
data_dir=top/'data';data_dir.mkdir()
data=(actual_lock_dir/'repo_ids.tsv').read_bytes()
assert len(data)==2787877 and H(data)=='84e8d23c96521d1bb9b7e6790376eb1167e139251ac49f1b139edd6420d91256'
assert H(data)==frozen_lock['projection_sha256'] and len(data)==frozen_lock['projection_bytes']
assert data.endswith(b'\n') and data.count(b'\n')==280408
assert all(x.isdigit() and int(x)>0 for x in data.splitlines())
(data_dir/'repo_ids.tsv').write_bytes(data)
ORIGINAL='''from sortedcontainers import SortedList
counts = {}
ranking = SortedList()
with open("repo_ids.tsv", "r", encoding="ascii") as stream:
    for line in stream:
        repo = int(line)
        old = counts.get(repo, 0)
        if old:
            ranking.remove((old, repo))
        new = old + 1
        counts[repo] = new
        ranking.add((new, repo))
for count, repo in ranking:
    print(repo, count)
'''.encode('utf-8')
lines=ORIGINAL.decode('utf-8').splitlines(keepends=True);assert lines[0]=='from sortedcontainers import SortedList\n'
REPEATED=(lines[0]+'import sys\nfor batch in range(int(sys.argv[1])):\n'+''.join('    '+line for line in lines[1:])).encode('utf-8')
(oracle_src/'entry.py').write_bytes(ORIGINAL);(oracle_src/'repeat.py').write_bytes(REPEATED)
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
from collections import Counter
actual_counts=Counter(map(int,data.splitlines()))
assert len(actual_counts)==120976 and sum(actual_counts.values())==280408
independent=''.join(f'{repo} {count}\n' for count,repo in sorted((count,repo) for repo,count in actual_counts.items())).encode('ascii')
assert oracle==independent, 'independent full exact rank verification differs'
assert len(oracle)==1449263 and H(oracle)=='687fc9c6a666ecb3d29e239d215109fc96f4eb00b54000db31e0aafcdda7fa23'
assert H(ORIGINAL)=='f5f8545645f9776827922957f63cf2504a89a35b2f76ec5a885e0ddf04c537e3'
native_src=top/'native-source';shutil.copytree(oracle_src,native_src)
audit_sources(root,native_src/'locked',[row]);native_incs=source_dirs([row],native_src/'locked')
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
save('identity.json',{'product':BASE,'tree':TREE,'sortedcontainers_archive_sha':digest,'fixed_natural_data':frozen_lock,'input_artifact':17750249941,'original_entry_sha':H(ORIGINAL),'repeated_driver_sha':H(REPEATED),'oracle_sha':H(oracle),'oracle_B':len(oracle),'frozen':frozen,'N':1,'primary':'CP3.12.13 versus native Linux directory AOT, CP3.9.25 semantic only','actual_rss_trials_not_yet_run':True})
print('FORMAL_COHORT_FIXED_INPUT',frozen_lock['records'],frozen_lock['distinct_repo_ids'],H(data),H(ORIGINAL),H(oracle),flush=True)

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
