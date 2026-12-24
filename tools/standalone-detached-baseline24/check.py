"""Test-only: actual canonical standalone pair and reduced copy; no product option or timing."""
import hashlib,json,os,pathlib,platform,re,shutil,sqlite3,stat,subprocess as sp,sys
from types import SimpleNamespace
from urllib.parse import urlparse
import xml.etree.ElementTree as ET
P=pathlib.Path
root=P.cwd().resolve()
sys.path[:0]=[str(root/'tests'),str(root/'tests/aot')]
from project_gate_contract import audit_sources,load_inputs
from run_projects_baseline import source_dirs
from manifest_verify import image_header,no_duplicate_keys
from manifest_files import check_artifacts
from application_layout import application_layout
from general_projects.onnx_cpu.symbols.proof import elf,debuglink,crc_check,tool
from general_projects.onnx_cpu.report_pair import same
import fetch_projects
BASE='72aa23da344f6bd08b9663d7e0ab9a41af8a050b';TREE='63eae2d82557fdced51babdcb36d82a52eae8639'
assert sys.platform=='linux' and platform.machine()=='x86_64'
top=P(os.environ['WORKROOT'])/'direct-symbols';top.mkdir()
receipts=top.parent/'standalone-symbols-receipts';receipts.mkdir()
cli=root/'target/release/ryupy'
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
assert good(['dotnet','--version'],root).strip()==b'10.0.404'
cpbins={'3.12.13':P(sys.executable).resolve(),'3.9.25':P(os.environ['CP39']).resolve()}
for ver,p in cpbins.items():assert good([p,'-IS','-c','import platform,sys;print(sys.implementation.name,platform.python_version())'],top).strip().decode()=='cpython '+ver
_,rows=load_inputs(root)
lock={}
for line in (root/'tests/projects/lock.tsv').read_text(encoding='utf-8').splitlines():
    if line and not line.startswith('#'):
        name,ver,file,digest,url=line.split('\t');lock[name,ver]=(file,digest,url)
def locked_sdist(row,src):
    locked=src/'locked';(locked/'_dist').mkdir(parents=True);name,ver=row['pypi'],row['version']
    filename,digest,url=lock[(name,ver)];assert row['deps']=='-' and filename.endswith('.tar.gz') and urlparse(url).hostname=='files.pythonhosted.org'
    archive=locked/'_dist'/filename;assert fetch_projects.download(url,archive)==digest
    fetch_projects.extract(archive,locked/f'{name}-{ver}')
    audit_sources(root,locked,[row])
    return source_dirs([row],locked),digest,locked
def clean(home,tmp):
    home.mkdir(exist_ok=True);tmp.mkdir(exist_ok=True)
    return {'PATH':'','HOME':str(home),'TMPDIR':str(tmp),'TEMP':str(tmp),'TMP':str(tmp),'LC_ALL':'C.UTF-8','PYTHONUTF8':'1','PYTHONHASHSEED':'0','PYTHON_COLORS':'0','PYTHONDONTWRITEBYTECODE':'1'}
def dbcheck(cwd):
    path=cwd/'portable.sqlite3'
    assert path.is_file()
    with sqlite3.connect(path) as db:assert db.execute('select * from records order by id').fetchall()==[(1,'原目录',b'\x00\xff'),(2,'待搬迁',b'abc')]
def run_direct(exe,args,cwd,tmp,audit):
    cwd.mkdir();audit.mkdir();e=clean(cwd/'home',tmp)
    e.update(PYTHONHOME='/absent',PYTHONPATH='/absent',DOTNET_ROOT='/absent',LD_DEBUG='libs',LD_DEBUG_OUTPUT=str(audit/'ld'))
    r=invoke([exe,*args],cwd,e,300)
    ld=list(audit.glob('ld.*'))
    assert len(ld)==1 and ld[0].stat().st_size>0,(audit,ld)
    data=ld[0].read_bytes()
    assert b'transferring control:' in data and not re.search(rb'libpython|RyuPy[.]CPython|libcoreclr|libhostfxr',data,re.I)
    assert not list(tmp.iterdir()),'standalone run left temporary data'
    return r,data
def strict_inventory(d,stem,expected_manifest):
    lay=application_layout(d,require_canonical=True);lay.check_public_root(d/stem)
    m=json.loads(lay.manifest.read_text(),object_pairs_hook=no_duplicate_keys)
    assert m==expected_manifest and lay.entry_kind=='native_aot' and lay.entry_name==stem
    files=check_artifacts(d,m['artifacts'],lay.relative_manifest,allow_omitted=True)
    disk={}
    for p in d.rglob('*'):
        assert not p.is_symlink(),p
        if p.is_file():disk[p.relative_to(d).as_posix()]=p
        else:assert p.is_dir()
    assert set(disk)==set(files),(set(disk)-set(files),set(files)-set(disk))
    roles={a['relative_path']:a['role'] for a in m['artifacts']};roles[lay.relative_manifest]='artifact_manifest_self'
    return {name:{'size':p.stat().st_size,'sha256':sha(p),'role':roles[name],'mode':stat.S_IMODE(p.stat().st_mode)} for name,p in files.items()}
def bytes_of(d):
    return sum(p.stat().st_size for p in d.rglob('*') if p.is_file())
def stage_pair(out,dist,stem,manifest,complete,reduced,kit):
    build=out/(stem+'.build');attempt,=build.glob('attempt-*')
    host=attempt/'ryupy-aot-0/host';project=host/'Host.csproj';xml=ET.parse(project)
    name=xml.findtext('PropertyGroup/AssemblyName')
    assert re.fullmatch(r'RyuPyAotHost_[0-9]+_[0-9]+_[0-9]+',name) and xml.findtext('PropertyGroup/PublishAot')=='true'
    assert (host/'sdk.version').read_text(encoding='utf-8-sig').strip()==manifest['toolchain']['sdk_version']=='10.0.404'
    filename=name+'.dbg';rel='internal/'+filename;exe=dist/stem;dbg=dist/rel
    assert [r['relative_path'] for r in manifest['artifacts'] if r['role']=='native_executable']==[stem]
    pairrow,=[r for r in manifest['artifacts'] if r['relative_path']==rel]
    assert pairrow['role']=='unclassified_sidecar' and pairrow['size']==dbg.stat().st_size
    assert not any(r.get('relative_path')==rel for r in manifest.get('resources',[]))
    assert not any(r.get('relative_file')==rel for r in manifest.get('module_locations',[]))
    assert not any(r.get('relative_file')==rel for r in manifest.get('native_bindings',[]))
    sdk_native=host/'bin/Release/net10.0/linux-x64/native';publish=host.parent/'publish'
    source_pairs=[(sdk_native/name,sdk_native/filename),(publish/name,publish/'internal'/filename)]
    identity={'sdk_entry':sha(source_pairs[0][0]),'publish_entry':sha(source_pairs[1][0]),'dist_entry':sha(exe),
              'sdk_dbg':sha(source_pairs[0][1]),'publish_dbg':sha(source_pairs[1][1]),'dist_dbg':sha(dbg)}
    print('STANDALONE_SAME_ROUND_PAIR',stem,identity,flush=True)
    # Refuse any postcanonical entry rewrite, even if the stale note still carries the SDK Build ID.
    for app,debug in source_pairs:
        same(app,exe);same(debug,dbg)
    build_id,crc=debuglink(exe,filename);crc_check(dbg,crc)
    table,dbg_id=elf(dbg);assert dbg_id==build_id and all(section in table for section in ('.debug_info ','.debug_line ','.symtab '))
    kit.mkdir(mode=0o700);pair=kit/'image';pair.mkdir(mode=0o700)
    shutil.copy2(exe,pair/stem);shutil.copy2(dbg,pair/filename)
    assert sha(pair/stem)==identity['dist_entry'] and sha(pair/filename)==identity['dist_dbg']
    program=host/'Program.cs'
    assert program.read_bytes()==b'internal static class Program { private static int Main(string[] args) => global::RyuPy.Generated.Module.Main(args); }\n'
    shutil.copy2(program,kit/'Program.cs')
    old_manifest=dist/'internal/ryupy-artifact.json';shutil.copy2(old_manifest,kit/'original.json')
    shutil.copytree(dist,reduced)
    # Test-only modified uncommitted copy. No original build/install file is altered.
    (reduced/rel).unlink()
    edited=json.loads(old_manifest.read_bytes(),object_pairs_hook=no_duplicate_keys);edited['artifacts'].remove(pairrow)
    payload=json.dumps(edited,ensure_ascii=False,indent=2).encode()+b'\n'
    (reduced/'internal/ryupy-artifact.json').write_bytes(payload);(kit/'standalone.json').write_bytes(payload)
    reduced_inventory=strict_inventory(reduced,stem,edited)
    assert set(complete)-set(reduced_inventory)=={rel} and set(reduced_inventory)-set(complete)==set()
    retained=set(reduced_inventory)-{'internal/ryupy-artifact.json'}
    assert all(reduced_inventory[k]==complete[k] for k in retained),sorted(retained)
    # Validate retained paired debug using real GNU lookup and original generated Main.
    symbol=name+'_Program__Main'
    nm=tool('nm','--defined-only',pair/filename)
    addr,=re.findall(r'^([0-9a-f]+) [tT] '+re.escape(symbol)+r'$',nm,re.M)
    direct=tool('addr2line','-f','-e',pair/filename,addr).splitlines()
    via=tool('addr2line','-f','-e',pair/stem,addr).splitlines()
    assert via==direct and direct[0]==symbol and '/Program.cs:1' in direct[1],direct
    bad=kit/'negative';shutil.copyfile(pair/filename,bad)
    with bad.open('r+b') as f:
        f.seek(-1,2);v=f.read(1)[0];f.seek(-1,2);f.write(bytes([v^1]))
    assert elf(bad)[1]==build_id
    try:crc_check(bad,crc)
    except ValueError:pass
    else:raise AssertionError('same build-id, corrupted CRC accepted')
    bad.unlink()
    proof={'schema':3,'mode':'standalone-test-only','entry':stem,'elf':{'build_id':build_id,'debuglink':filename,'crc32':f'{crc:08x}','symbol':symbol,'address':addr,'line':direct[1]},
           'detached':pairrow,'identity':identity,'sha256':{'image':sha(pair/stem),'debug':sha(pair/filename),'original':sha(kit/'original.json'),'standalone':sha(kit/'standalone.json')},
           'same_path_retained':sorted(retained),'crc_corruption_rejected':True}
    (kit/'pair.json').write_text(json.dumps(proof,indent=2,ensure_ascii=False)+'\n')
    assert strict_inventory(dist,stem,manifest)==complete
    return edited,reduced_inventory,proof
payload_index,=list((root/'target/release/build').glob('ryupy-driver-*/out/runtime_payload.rs'))
decl,=[line for line in payload_index.read_text(encoding='utf-8').splitlines() if line.startswith('("RyuPy.Runtime.dll", include_bytes!(')]
runtime=P(json.loads(decl.removeprefix('("RyuPy.Runtime.dll", include_bytes!(').removesuffix(')),')))
assert runtime.resolve()==(payload_index.parent/'dotnet-artifacts/bin/RyuPy.CPython/release/RyuPy.Runtime.dll').resolve()
runtime_sha=sha(runtime)
results={}
for ident in ('pyfiglet','sqlite-portable'):
    case=top/ident;case.mkdir();src=case/'src';src.mkdir();args=[];locked=None;row=None;archive_sha=None
    if ident=='sqlite-portable':
        entry_src=root/'tests/aot/sqlite3/portable.py';incs=[];args=['seed']
    else:
        row,=[r for r in rows if r['id']==ident];entry_src=root/'tests/projects'/row['entry'];incs,archive_sha,locked=locked_sdist(row,src)
        assert not any((P('/usr/local/share/pyfiglet')/('standard.'+ext)).exists() for ext in ('flf','tlf'))
    entry=src/entry_src.name;entry.write_bytes(entry_src.read_bytes());stem=entry.stem
    refs={}
    for ver,cp in cpbins.items():
        cwd=case/('cp-'+ver);cwd.mkdir();e=clean(cwd/'home',cwd/'tmp')
        refs[ver]=invoke([cp,'-SB',entry,*args],cwd,dict(e,PYTHONPATH=os.pathsep.join(map(str,incs))),180)
        if ident=='sqlite-portable':dbcheck(cwd)
    assert eq(*refs.values()) and all(r.returncode==0 and not r.stderr and r.stdout for r in refs.values())
    ref=refs['3.12.13'];print('STANDALONE_DUAL_CP',ident,receipt(ref),flush=True)
    out=src/'out'
    built=invoke([cli,'--native',entry,'--mode','standalone','-o',out,*[x for p in incs for x in ('-I',p)]],src,env,1200)
    print('STANDALONE_ACTUAL_BUILD',ident,receipt(built),flush=True);assert built.returncode==0
    assert entry.read_bytes()==entry_src.read_bytes() and not (out/(stem+'.onefile')).exists()
    if locked is not None:audit_sources(root,locked,[row])
    dist=out/(stem+'.dist');inner=dist/stem;image_header(inner,'linux-x64')
    layout=application_layout(dist,require_canonical=True)
    assert layout.entry_kind=='native_aot' and layout.entry_name==stem
    manifest=json.loads(layout.manifest.read_text(),object_pairs_hook=no_duplicate_keys)
    assert manifest['target']['rid']=='linux-x64' and manifest['kind']=='ryupy-native-aot-artifact'
    complete=strict_inventory(dist,stem,manifest)
    assert not any(P(p).name=='cpython-provider.json' or 'libpython' in p.lower() or P(p).suffix in ('.py','.pyc','.dll') for p in complete)
    assert complete['internal/.ryupy-layout.json']['role']=='application_layout'
    assert complete['internal/libe_sqlite3.so']['role']=='runtime_native_dependency'
    assert complete['internal/ThirdPartyNotices.sqlite3.txt']['role']=='runtime_dependency_license'
    assert complete['internal/ThirdPartyNotices.sqlite3.txt']['sha256']==sha(root/'runtime/RyuPy.Runtime/ThirdPartyNotices.sqlite3.txt')
    assert manifest['scope']['dynamic_dependency_closure_complete'] is False and manifest['scope']['native_retention_proven'] is False
    resource=None
    if ident=='pyfiglet':
        resource='internal/resources/v1/modules/pyfiglet/fonts/standard.flf'
        source_font,=[p for inc in incs for p in P(inc).rglob('standard.flf') if p.parent.name=='fonts']
        assert complete[resource]['sha256']==sha(source_font)
        assert any(a.get('relative_path')==resource for a in manifest['resources'])
    rsp,=list((out/(stem+'.build')).rglob('*.ilc.rsp'))
    assert stem.encode()+b'.dll' in rsp.read_bytes()
    rr=[P(line.strip()[3:].strip('"')) for line in rsp.read_text(encoding='utf-8-sig').splitlines() if line.strip().startswith('-r:') and P(line.strip()[3:].strip('"')).name=='RyuPy.Runtime.dll']
    actual_runtime,=rr;assert sha(actual_runtime)==runtime_sha
    moved_full=case/'原完整 运行目录';moved_reduced=case/'搬迁 精简目录';kit=case/'私有 离线符号'
    shutil.copytree(dist,moved_full)
    edited,reduced,proof=stage_pair(out,dist,stem,manifest,complete,moved_reduced,kit)
    before=sum(v['size'] for v in complete.values());after=sum(v['size'] for v in reduced.values());kit_bytes=bytes_of(kit)
    assert before-after==proof['detached']['size']+complete['internal/ryupy-artifact.json']['size']-reduced['internal/ryupy-artifact.json']['size']
    assert before>after and after+kit_bytes>before
    evidence={'entry_source_sha':sha(entry),'archive_sha':archive_sha,'actual_ILC_rsp_sha':sha(rsp),'runtime_sha':runtime_sha,'resource':resource,
              'complete':complete,'reduced':reduced,'proof':proof,'logical_full_bytes':before,'logical_runtime_bytes':after,
              'symbol_kit_bytes':kit_bytes,'combined_runtime_kit_bytes':after+kit_bytes,'reduction_bytes':before-after,
              'reduction_fraction':(before-after)/before,'oracle':receipt(ref),'runs':[]}
    shutil.rmtree(src);assert not src.exists()
    # Move the kit outside either runtime directory. Neither is launched under the source or build tree.
    for label,folder,expected_manifest,expected in [('full',moved_full,manifest,complete),('reduced',moved_reduced,edited,reduced)]:
        assert strict_inventory(folder,stem,expected_manifest)==expected
        cwd=case/('run-'+label);audit=case/('loader-'+label);tmp=case/('tmp-'+label)
        r,data=run_direct(folder/stem,args,cwd,tmp,audit)
        assert eq(r,ref),(ident,label,receipt(r))
        if ident=='sqlite-portable':
            dbcheck(cwd)
            assert any(b'calling init:' in line and str(folder/'internal/libe_sqlite3.so').encode() in line for line in data.splitlines()),(ident,label,'actual relocated internal SQLite init not observed')
        assert str(kit).encode() not in data
        assert strict_inventory(folder,stem,expected_manifest)==expected
        evidence['runs'].append({'mode':label,'receipt':receipt(r),'loader_sha256':H(data),'one_loader_process':True,'tmp_empty':True,'sqlite_actual_native_init':ident=='sqlite-portable'})
    assert bytes_of(kit)==kit_bytes and sha(kit/'image'/proof['elf']['debuglink'])==proof['sha256']['debug']
    dump(ident,evidence);results[ident]=evidence
    print('STANDALONE_DEBUG_DELIVERY_PAIR',ident,json.dumps({k:evidence[k] for k in ('logical_full_bytes','logical_runtime_bytes','symbol_kit_bytes','combined_runtime_kit_bytes','reduction_bytes','reduction_fraction','runs')},ensure_ascii=False),flush=True)
dump('overall',{'product':BASE,'tree':TREE,'projects':results,'notes':'Test-only same-build canonical standalone copied distribution, only verified SDK debug path and exactly corresponding manifest row externalized; no production flag or performance/timing/RSS claim.'})
