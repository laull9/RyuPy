"""精确 v16 公开 standalone 实物布局；仅测试，不改产品或默认。"""
import hashlib,json,os,pathlib,platform,re,shutil,sqlite3,subprocess as sp,sys
from urllib.parse import urlparse
P=pathlib.Path;root=P.cwd();sys.path.insert(0,str(root/'tests'));sys.path.insert(0,str(root/'tests/aot'))
from project_gate_contract import audit_sources,load_inputs
from run_projects_baseline import source_dirs
from manifest_verify import image_header,no_duplicate_keys
from manifest_files import check_artifacts
from application_layout import application_layout
from project_cost import product
import fetch_projects
BASE='d581c7ca9a462d395468c0f80effa7d8572b6319';TREE='b7059e6ebbcd73fd5639970efbca91ba6120a08a'
assert sys.platform=='linux' and platform.machine()=='x86_64'
top=P(os.environ['WORKROOT'])/'direct';top.mkdir();receipts=top.parent/'receipts';receipts.mkdir();cli=root/'target/release/ryupy'
env={k:v for k,v in os.environ.items() if not k.startswith(('RYUPY_','DOTNET_EventPipe','PYTHONWARNINGS','PYTHONPATH','LD_DEBUG','LD_LIBRARY_PATH'))}
env.update(PYTHONHASHSEED='0',PYTHON_COLORS='0',PYTHONDONTWRITEBYTECODE='1')
def invoke(cmd,cwd,e=env,limit=300):return sp.run(cmd,cwd=cwd,env=e,capture_output=True,timeout=limit)
def good(cmd,cwd,e=env,limit=300):
    r=invoke(cmd,cwd,e,limit);assert r.returncode==0,(cmd,r.stderr[-1500:]);return r.stdout
def H(b):return hashlib.sha256(b).hexdigest()
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def receipt(r):return {'exit':r.returncode,'stdout_B':len(r.stdout),'stdout_sha':H(r.stdout),'stderr_B':len(r.stderr),'stderr_sha':H(r.stderr),'error':r.stderr.decode('utf-8','backslashreplace')[-1500:]}
def eq(a,b):return (a.returncode,a.stdout,a.stderr)==(b.returncode,b.stdout,b.stderr)
def dump(name,value):(receipts/(name+'.json')).write_text(json.dumps(value,ensure_ascii=False,indent=2,sort_keys=True)+'\n',encoding='utf-8')
assert good(['git','rev-parse','HEAD'],root).strip().decode()==BASE and good(['git','rev-parse','HEAD^{tree}'],root).strip().decode()==TREE
assert not good(['git','status','--porcelain','--untracked-files=no'],root).strip()
assert good(['dotnet','--version'],root).strip()==b'10.0.403'
cpbins={'3.12.13':P(sys.executable).resolve(),'3.9.25':P(os.environ['CP39']).resolve()}
for ver,p in cpbins.items():assert good([p,'-IS','-c','import platform,sys;print(sys.implementation.name,platform.python_version())'],top).strip().decode()=='cpython '+ver
_,rows=load_inputs(root)
lock={}
for line in (root/'tests/projects/lock.tsv').read_text(encoding='utf-8').splitlines():
    if line and not line.startswith('#'):
        name,ver,file,digest,url=line.split('\t');lock[name,ver]=(file,digest,url)
def locked_sdist(row,src):
    locked=src/'locked';(locked/'_dist').mkdir(parents=True);name,ver=row['pypi'],row['version']
    filename,digest,url=lock[name,ver];assert row['deps']=='-' and filename.endswith('.tar.gz') and urlparse(url).hostname=='files.pythonhosted.org'
    archive=locked/'_dist'/filename;assert fetch_projects.download(url,archive)==digest
    fetch_projects.extract(archive,locked/f'{name}-{ver}');audit_sources(root,locked,[row])
    return source_dirs([row],locked),digest
def clean(home,tmp):
    home.mkdir(exist_ok=True);tmp.mkdir(exist_ok=True)
    return {'PATH':'','HOME':str(home),'TMPDIR':str(tmp),'TEMP':str(tmp),'TMP':str(tmp),'LC_ALL':'C.UTF-8','PYTHONUTF8':'1','PYTHONHASHSEED':'0','PYTHON_COLORS':'0','PYTHONDONTWRITEBYTECODE':'1'}
def dbcheck(cwd):
    path=cwd/'portable.sqlite3'
    assert path.is_file()
    with sqlite3.connect(path) as db:assert db.execute('select * from records order by id').fetchall()==[(1,'原目录',b'\x00\xff'),(2,'待搬迁',b'abc')]
def elf_needed(p):
    return [re.search(r'\[(.*?)\]',line).group(1) for line in good(['readelf','-dW',p],top).decode('utf-8','replace').splitlines() if '(NEEDED)' in line and re.search(r'\[(.*?)\]',line)]
payload_index,=list((root/'target/release/build').glob('ryupy-driver-*/out/runtime_payload.rs'))
decl,=[line for line in payload_index.read_text(encoding='utf-8').splitlines() if line.startswith('("RyuPy.Runtime.dll", include_bytes!(')]
runtime_path=json.loads(decl.removeprefix('("RyuPy.Runtime.dll", include_bytes!(').removesuffix(')),'))
runtime=P(runtime_path)
assert runtime.resolve()==(payload_index.parent/'dotnet-artifacts/bin/RyuPy.CPython/release/RyuPy.Runtime.dll').resolve()
runtime_sha=sha(runtime)

selected=('pyfiglet','sqlite-portable');results={}  # Sorted 已通过前次物理门51482992401；仅续未完两项
def run_direct(exe,args,cwd,tmp,audit):
    cwd.mkdir();audit.mkdir();e=clean(cwd/'home',tmp)
    e.update(PYTHONHOME='/absent',PYTHONPATH='/absent',DOTNET_ROOT='/absent',LD_DEBUG='libs',LD_DEBUG_OUTPUT=str(audit/'ld'))
    r=invoke([exe,*args],cwd,e,300)
    ld=list(audit.glob('ld.*'))
    assert len(ld)==1 and ld[0].stat().st_size>0,(audit,ld)
    data=ld[0].read_bytes()
    assert not re.search(rb'libpython|RyuPy[.]CPython|libcoreclr|libhostfxr',data,re.I)
    assert not list(tmp.iterdir()),'standalone run left temporary data'
    return r,data

for ident in selected:
    case=top/ident;case.mkdir();src=case/'src';src.mkdir();args=[];roots=[]
    if ident=='sqlite-portable':
        entry_src=root/'tests/aot/sqlite3/portable.py';incs=[];archive_sha=None;args=['seed']
    else:
        row,=[r for r in rows if r['id']==ident];entry_src=root/'tests/projects'/row['entry'];incs,archive_sha=locked_sdist(row,src);roots=[row['import']]
    entry=src/entry_src.name;entry.write_bytes(entry_src.read_bytes());stem=entry.stem
    refs={}
    for ver,cp in cpbins.items():
        cwd=case/('cp-'+ver);cwd.mkdir();e=clean(cwd/'home',cwd/'tmp')
        refs[ver]=invoke([cp,'-SB',entry,*args],cwd,dict(e,PYTHONPATH=os.pathsep.join(map(str,incs))),180)
        if ident=='sqlite-portable':dbcheck(cwd)
    assert eq(*refs.values()) and all(r.returncode==0 and not r.stderr and r.stdout for r in refs.values())
    ref=refs['3.12.13'];print('DIRECT_DUAL_CP',ident,receipt(ref),flush=True)
    out=src/'out'
    command=[cli,'--native',entry,'--mode','standalone','-o',out,*[x for p in incs for x in ('-I',p)]]
    built=invoke(command,src,env,1200)
    print('DIRECT_ACTUAL_BUILD',ident,receipt(built),flush=True);assert built.returncode==0
    dist=out/(stem+'.dist');inner=dist/stem
    assert not (out/(stem+'.onefile')).exists()
    image_header(inner,'linux-x64')
    layout=application_layout(dist,require_canonical=True)
    assert layout.entry_kind=='native_aot' and layout.entry_name==stem
    layout.check_public_root(inner)
    manifest=json.loads(layout.manifest.read_text(),object_pairs_hook=no_duplicate_keys)
    owned=product(dist,stem,roots)
    def inventory(d,expected_manifest):
        lay=application_layout(d,require_canonical=True)
        lay.check_public_root(d/stem)
        m=json.loads(lay.manifest.read_text(),object_pairs_hook=no_duplicate_keys)
        assert m==expected_manifest
        files=check_artifacts(d,m['artifacts'],lay.relative_manifest,allow_omitted=True)
        disk={p.relative_to(d).as_posix():p for p in d.rglob('*') if p.is_file()}
        assert set(disk)==set(files),(set(disk)-set(files),set(files)-set(disk))
        roles={a['relative_path']:a['role'] for a in m['artifacts']}
        roles[lay.relative_manifest]='artifact_manifest_self'
        return {name:{'size':p.stat().st_size,'sha256':sha(p),'role':roles[name]} for name,p in files.items()}
    expected=inventory(dist,manifest)
    assert all(p==stem or p.startswith('internal/') for p in expected)
    assert not any(P(p).name=='cpython-provider.json' or 'libpython' in p.lower() or P(p).suffix in ('.py','.pyc') for p in expected)
    assert expected['internal/.ryupy-layout.json']['role']=='application_layout'
    assert expected['internal/libe_sqlite3.so']['role']=='runtime_native_dependency'
    assert expected['internal/ThirdPartyNotices.sqlite3.txt']['role']=='runtime_dependency_license'
    assert expected['internal/ThirdPartyNotices.sqlite3.txt']['sha256']==sha(root/'runtime/RyuPy.Runtime/ThirdPartyNotices.sqlite3.txt')
    assert manifest['scope']['dynamic_dependency_closure_complete'] is False
    assert manifest['scope']['native_retention_proven'] is False
    resource=''
    if ident=='pyfiglet':
        resource='internal/resources/v1/modules/pyfiglet/fonts/standard.flf'
        assert resource in expected
        source_font,=[p for inc in incs for p in P(inc).rglob('standard.flf') if p.parent.name=='fonts']
        assert expected[resource]['sha256']==sha(source_font)
        assert any(a.get('relative_path')==resource for a in manifest['resources'])
        assert any(x['relative_file'].startswith('internal/resources/v1/modules/pyfiglet/') for x in manifest['module_locations'])
    rsp,=list((out/(stem+'.build')).rglob('*.ilc.rsp'))
    assert stem.encode()+b'.dll' in rsp.read_bytes()
    rr=[P(line.strip()[3:].strip('"')) for line in rsp.read_text(encoding='utf-8-sig').splitlines() if line.strip().startswith('-r:') and P(line.strip()[3:].strip('"')).name=='RyuPy.Runtime.dll']
    actual_runtime,=rr;assert sha(actual_runtime)==runtime_sha
    evidence={'entry_source_sha':sha(entry),'archive_sha':archive_sha,'source_output':receipt(ref),'manifest_scope':manifest['scope'],'inventory':expected,'logical_bytes':sum(r['size'] for r in expected.values()),'inner_DT_NEEDED':elf_needed(inner),'runtime_sha':runtime_sha,'actual_ILC_rsp_sha':sha(rsp),'resource':resource,'marker':json.loads((dist/'internal/.ryupy-layout.json').read_text())}
    moved=case/'迁移 & standalone'
    shutil.copytree(dist,moved)
    shutil.rmtree(src);assert not src.exists()
    exe=moved/stem
    assert inventory(moved,manifest)==expected
    evidence['moved_runs']=[]
    for n in (1,2):
        cwd=case/('run-'+str(n));audit=case/('loader-'+str(n));tmp=case/('tmp-'+str(n))
        r,data=run_direct(exe,args,cwd,tmp,audit)
        assert eq(r,ref),(ident,receipt(r))
        if ident=='sqlite-portable':
            dbcheck(cwd)
            assert str(moved/'internal/libe_sqlite3.so').encode() in data,(ident,'actual internal SQLite loader not observed')
            assert any(b'calling init:' in line and str(moved/'internal/libe_sqlite3.so').encode() in line for line in data.splitlines()),(ident,'actual internal SQLite init not observed')
        assert inventory(moved,manifest)==expected
        evidence['moved_runs'].append({'receipt':receipt(r),'one_direct_loader_process':True,'no_cpython_or_coreclr':True,'actual_internal_sqlite_loader':ident=='sqlite-portable','temporary_directory_empty_after_exit':True})
    dump(ident,evidence);results[ident]=evidence
    print('DIRECT_REAL_MOVED',ident,json.dumps({'files':len(expected),'logical_bytes':evidence['logical_bytes'],'entry_B':expected[stem]['size'],'internal_B':evidence['logical_bytes']-expected[stem]['size'],'scope':evidence['manifest_scope'],'resource':resource,'runs':evidence['moved_runs']},ensure_ascii=False),flush=True)

dump('overall',{'product':BASE,'tree':TREE,'projects':results,'notes':'Public app --mode standalone, exact original complete tree relocated and source/build removed. One direct loader per run and empty own TMPDIR after exit; prior independent qualified trace addresses actual OneFile extraction versus directory. No true-single claim; no timings, RSS or product changes.'})
