"""Exact v28 own hosted Windows x64/macOS arm64 real native deployment.
Only test-only checker. CPython is oracle, never runtime provider."""
import base64,csv,hashlib,io,json,os,pathlib,platform,re,shutil,sqlite3,stat,struct,subprocess as sp,sys,time,urllib.request,zipfile
import xml.etree.ElementTree as ET
import tarfile
from urllib.parse import urlparse
P=pathlib.Path
root=P.cwd().resolve();harness=P(__file__).resolve().parent
sys.path[:0]=[str(root/'tests'),str(root/'tests/aot')]
from project_gate_contract import audit_sources,load_inputs
from run_projects_baseline import source_dirs
import fetch_projects
from manifest_verify import image_header,no_duplicate_keys
from manifest_files import check_artifacts,plain_stat
from application_layout import application_layout
from runtime_dependencies import NATIVE,validate_runtime_dependencies
BASE='a17ec89c90b91d9bec7f236b732838fd93273b20';TREE='e3550bb368d6487754c1b94e80d7e5e31b7527ed'
win=os.name=='nt';rid='win-x64' if win else 'osx-arm64';suffix='.exe' if win else ''
assert (win and platform.machine().lower() in ('amd64','x86_64')) or (sys.platform=='darwin' and platform.machine()=='arm64')
library=NATIVE[rid]
work=P(os.environ['WORKROOT']).resolve()
top=work/'p';top.mkdir();receipts=work/'receipts';receipts.mkdir()
cli=root/'target/release'/('ryupy'+suffix)
assert cli.is_file()
env={k:v for k,v in os.environ.items() if not k.startswith(('RYUPY_','DOTNET_EventPipe','DOTNET_EnableEventPipe','PYTHONWARNINGS','PYTHONPATH','DYLD_','LD_DEBUG','LD_LIBRARY_PATH'))}
env.update(PYTHONHASHSEED='0',PYTHON_COLORS='0',PYTHONDONTWRITEBYTECODE='1',PYTHONUTF8='1',PYTHONIOENCODING='utf-8')
def invoke(cmd,cwd,e=env,limit=300):return sp.run([str(x) for x in cmd],cwd=str(cwd),env=e,capture_output=True,timeout=limit)
def good(cmd,cwd,e=env,limit=300):
    r=invoke(cmd,cwd,e,limit);assert r.returncode==0,(cmd,r.returncode,r.stderr[-2000:],r.stdout[-2000:])
    return r.stdout
def H(b):return hashlib.sha256(b).hexdigest()
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def receipt(r):return {'exit':r.returncode,'stdout_B':len(r.stdout),'stdout_sha':H(r.stdout),'stderr_B':len(r.stderr),'stderr_sha':H(r.stderr),'stdout':r.stdout.decode('utf-8','backslashreplace')[-1500:],'error':r.stderr.decode('utf-8','backslashreplace')[-3000:]}
def eq(a,b):return (a.returncode,a.stdout,a.stderr)==(b.returncode,b.stdout,b.stderr)
def dump(name,value):(receipts/(name+'.json')).write_text(json.dumps(value,ensure_ascii=False,indent=2,sort_keys=True,default=str)+'\n',encoding='utf-8')
def raw(label,r):
    p=receipts/label;p.mkdir(parents=True,exist_ok=True)
    (p/'stdout').write_bytes(r.stdout);(p/'stderr').write_bytes(r.stderr)
    (p/'status.json').write_text(json.dumps(receipt(r),ensure_ascii=False),encoding='utf-8')
def clean(home,tmp):
    home.mkdir(parents=True,exist_ok=True);tmp.mkdir(parents=True,exist_ok=True)
    e={'PATH':'','HOME':str(home),'TMPDIR':str(tmp),'TEMP':str(tmp),'TMP':str(tmp),'LC_ALL':'C.UTF-8','PYTHONUTF8':'1','PYTHONIOENCODING':'utf-8','PYTHONHASHSEED':'0','PYTHON_COLORS':'0','PYTHONDONTWRITEBYTECODE':'1','PYTHONTZPATH':''}
    if win:
        for k in ('SystemRoot','WINDIR','COMSPEC'):
            if k in os.environ:e[k]=os.environ[k]
        for key,leaf in [('APPDATA','roaming'),('LOCALAPPDATA','local'),('USERPROFILE','profile')]:
            d=home/leaf;d.mkdir(exist_ok=True);e[key]=str(d)
    return e
assert good(['git','rev-parse','HEAD'],root).strip().decode()==BASE
assert good(['git','rev-parse','HEAD^{tree}'],root).strip().decode()==TREE
assert not good(['git','status','--porcelain','--untracked-files=no'],root).strip()
assert good(['dotnet','--version'],root).strip()==b'10.0.404'
rust=good(['rustc','-vV'],root).decode();assert 'release: 1.99.1' in rust and ('host: x86_64-pc-windows-msvc' if win else 'host: aarch64-apple-darwin') in rust
cpbins={'3.12.13':P(sys.executable).resolve(),'3.9.25':P(os.environ['CP39']).resolve()}
for v,p in cpbins.items():assert good([p,'-IS','-c','import platform,sys; print(sys.implementation.name,platform.python_version())'],top).strip().decode()=='cpython '+v
assert good(['git','hash-object','tests/projects/entries/sortedcontainers_sample.py'],root).strip()==b'82ad6ed254313e0b746d4ce2bd4c77321b67a860'
assert good(['git','hash-object','tests/projects/entries/pyfiglet_sample.py'],root).strip()==b'823e526e3e9d93a446c036097b074740a28e7ebd'
assert good(['git','hash-object','tests/aot/sqlite3/portable.py'],root).strip()==b'b3ef51abfc00452e35e4d51a87baeaf7d87be6fa'
payload,=list((root/'target/release/build').glob('ryupy-driver-*/out/runtime_payload.rs'))
embedded={}
for line in payload.read_text(encoding='utf-8').splitlines():
    m=re.fullmatch(r'\((.+), include_bytes!\((.+)\)\),',line)
    if m:
        name=json.loads(m[1]);p=P(json.loads(m[2])).resolve(strict=True);assert name not in embedded;embedded[name]=p
runtime=embedded['RyuPy.Runtime.dll'];notice=embedded['ThirdPartyNotices.sqlite3.txt'];native=embedded['runtimes/'+rid+'/native/'+library]
assert runtime==(payload.parent/'dotnet-artifacts/bin/RyuPy.CPython/release/RyuPy.Runtime.dll').resolve()
actual={'rid':rid,'sdk':'10.0.404','rust':rust,'BASE':BASE,'TREE':TREE,'runtime_sha':sha(runtime),'native_sha':sha(native),'notice_sha':sha(notice),'runtime_path':str(runtime),'native_path':str(native)}
print('V28_CROSS_ACTUAL_BUILD_IDENTITY',json.dumps(actual,ensure_ascii=False),flush=True);dump('build-identity',actual)
WHEELS={
    'pyfiglet':('1.0.2','pyfiglet-1.0.2-py3-none-any.whl','889b351d79c99e50a3f619c8f8e6ffdb27fd8c939fc43ecbd7559bd57d5f93ea','1a03bef6fff907e212d67a0003f8ea4819307bba91b2856074a0763dd483ccc4','pyfiglet.fonts',['standard.flf']),
}
def safe_name(s):
    p=pathlib.PurePosixPath(s)
    assert s and not p.is_absolute() and p.as_posix()==s and all(x not in ('','.','..') for x in s.split('/')) and '\\' not in s, s
    return p
def record_rows(text):
    rows={}
    for row in csv.reader(io.StringIO(text,newline='')):
        assert len(row)==3 and row[0] not in rows,row
        rows[row[0]]=tuple(row[1:])
    return rows
def record_hash(data):return 'sha256='+base64.urlsafe_b64encode(hashlib.sha256(data).digest()).rstrip(b'=').decode('ascii')
def download_install(name,work):
    version,filename,digest,blake,anchor,files=WHEELS[name]
    wheel=work/filename
    url=f'https://files.pythonhosted.org/packages/{blake[:2]}/{blake[2:4]}/{blake[4:]}/{filename}'
    with urllib.request.urlopen(urllib.request.Request(url,headers={'User-Agent':'RyuPy frozen wheel resource test'}),timeout=60) as response:
        assert urlparse(response.geturl()).hostname=='files.pythonhosted.org'
        raw=response.read(4*1024*1024+1)
    assert len(raw)<=4*1024*1024 and H(raw)==digest
    wheel.write_bytes(raw)
    site=work/'site';site.mkdir()
    installed=invoke(['uv','pip','install','--python',cpbins['3.12.13'],'--target',site,'--no-deps','--no-index',wheel],work)
    print('WHEEL_UV_INSTALL',name,receipt(installed),flush=True)
    assert installed.returncode==0
    with zipfile.ZipFile(wheel) as z:
        members=[i for i in z.infolist() if not i.is_dir()]
        names={i.filename for i in members}
        assert len(names)==len(members)
        for i in members:
            safe_name(i.filename)
            assert not stat.S_ISLNK(i.external_attr>>16)
        record,=[x for x in names if x.endswith('.dist-info/RECORD')]
        dist=record.rsplit('/',1)[0]
        assert dist==f'{name}-{version}.dist-info',(dist,name,version)
        original=z.read(record)
        records=record_rows(original.decode('utf-8'))
        assert set(records)==names and records[record]==('','')
        for path,row in records.items():
            safe_name(path)
            if path!=record:
                data=z.read(path)
                assert row==(record_hash(data),str(len(data))),(path,row)
        installed_record=(site/record).read_bytes()
        rows=record_rows(installed_record.decode('utf-8'))
        package={p:row for p,row in records.items() if p.startswith(name+'/')}
        assert package
        for path,row in package.items():
            assert path in rows and rows[path]==row and (site/path).is_file() and not (site/path).is_symlink()
            assert (site/path).read_bytes()==z.read(path),(name,path)
        for metadata in ('WHEEL','METADATA'):
            p=dist+'/'+metadata
            assert (site/p).read_bytes()==z.read(p) and rows[p]==records[p]
        assert f'Name: {name}\n'.lower() in z.read(dist+'/METADATA').decode().lower()
        assert f'Version: {version}\n' in z.read(dist+'/METADATA').decode()
        root_package=name+'/__init__.py';anchor_package=anchor.replace('.','/')+'/__init__.py'
        assert root_package in package and anchor_package in package
        selected={}
        for file in files:
            path=anchor.replace('.','/')+'/'+file;raw=z.read(path)
            selected[path]={'sha256':H(raw),'size':len(raw),'record':records[path][0],'installed_record':rows[path][0],'archive':filename,'owner':dist}
        license_files={p:{'sha256':H(z.read(p)),'size':len(z.read(p))} for p in names if (p.startswith(dist+'/') or p.startswith(name+'/')) and 'license' in P(p).name.lower()}
        evidence={'name':name,'version':version,'url':url,'archive_sha256':digest,'archive_size':wheel.stat().st_size,'wheel_record_sha256':H(original),'installed_record_sha256':H(installed_record),'archived_file_count':len(names),'verified_installed_package_files':len(package),'distribution':dist,'source_package_records':{k:records[k] for k in (root_package,anchor_package)},'selected':selected,'license_files':license_files}
        assert all(i['record']==i['installed_record'] for i in selected.values())
        dump(name+'-wheel',evidence)
        print('WHEEL_RECORD_VERIFIED',name,json.dumps(evidence,ensure_ascii=False),flush=True)
    return site,anchor,files,evidence

def dual_cp(case,entry,incs,mode=None):
    refs={}
    for ver,cp in cpbins.items():
        cwd=case/('cp-'+ver);cwd.mkdir(exist_ok=True);e=clean(cwd/'home',cwd/'tmp')
        if incs:e['PYTHONPATH']=os.pathsep.join(str(x) for x in incs)
        r=invoke([cp,'-SB',entry,*([mode] if mode else [])],cwd,e)
        raw(case.name+'-CP-'+ver+'-'+(mode or 'main'),r);refs[ver]=r
    assert eq(*refs.values()) and all(x.returncode==0 and not x.stderr and x.stdout for x in refs.values()),{v:receipt(r) for v,r in refs.items()}
    print('V28_CROSS_DUAL_CP',rid,case.name,mode,{v:receipt(r) for v,r in refs.items()},flush=True)
    return refs['3.12.13']
def db_records(path):
    assert path.is_file()
    db=sqlite3.connect(path)
    try:return db.execute('select * from records order by id').fetchall()
    finally:db.close()
seed_rows=[(1,'原目录',b'\x00\xff'),(2,'待搬迁',b'abc')]
all_rows=seed_rows+[(3,'搬迁后',b'\x01\x02')]
def foreign_native_header(path):
    data=path.read_bytes()
    if win:
        assert data[:2]==b'MZ';i=struct.unpack_from('<I',data,60)[0]
        assert data[i:i+4]==b'PE\0\0' and struct.unpack_from('<H',data,i+4)[0]==0x8664
        assert struct.unpack_from('<H',data,i+22)[0]&0x2000 and struct.unpack_from('<H',data,i+24)[0]==0x20b
        assert struct.unpack_from('<II',data,i+24+224)==(0,0)
    else:
        assert struct.unpack_from('<II',data)==(0xfeedfacf,0x100000c) and struct.unpack_from('<I',data,12)[0]==6
def tree_inventory(d,stem,canonical):
    lay=application_layout(d,require_canonical=canonical)
    exe=d/(stem+suffix);assert lay.canonical==canonical
    if canonical:
        assert lay.entry_kind=='native_aot' and lay.entry_name==stem+suffix;lay.check_public_root(exe)
    m=json.loads(lay.manifest.read_text(encoding='utf-8'),object_pairs_hook=no_duplicate_keys)
    assert m['kind']=='ryupy-native-aot-artifact' and m['target']['rid']==rid and m['toolchain']['sdk_version']=='10.0.404'
    lay.check_artifact_paths(m['artifacts']);validate_runtime_dependencies(m['artifacts'],rid)
    files=check_artifacts(d,m['artifacts'],lay.relative_manifest,windows=win,allow_omitted=True)
    disk={}
    for p in d.rglob('*'):
        if p.is_dir():plain_stat(p,directory=True)
        else:plain_stat(p);disk[p.relative_to(d).as_posix()]=p
    assert set(disk)==set(files),(set(disk)-set(files),set(files)-set(disk))
    roles={a['relative_path']:a['role'] for a in m['artifacts']};roles[lay.relative_manifest]='artifact_manifest_self'
    inv={n:{'size':p.stat().st_size,'sha256':sha(p),'role':roles[n]} for n,p in files.items()}
    assert len([n for n,v in inv.items() if v['role']=='native_executable'])==1
    pref='internal/' if canonical else ''
    assert inv[pref+library]['role']=='runtime_native_dependency'
    assert inv[pref+library]['sha256']==actual['native_sha'] and inv[pref+'ThirdPartyNotices.sqlite3.txt']['role']=='runtime_dependency_license'
    assert inv[pref+'ThirdPartyNotices.sqlite3.txt']['sha256']==actual['notice_sha']
    assert not any(P(n).name.lower()=='cpython-provider.json' or 'libpython' in n.lower() or 'ryupy.cpython' in n.lower() or P(n).suffix.lower() in ('.py','.pyc','.pyo','.pyd') or (P(n).suffix.lower()=='.dll' and P(n).name!=library) for n in inv)
    image_header(exe,rid);foreign_native_header(d/(pref+library))
    return m,inv
def static_links(p,label):
    if win:cmd=['dumpbin','/dependents',p]
    else:cmd=['/usr/bin/otool','-L',p]
    r=invoke(cmd,top);raw(label+'-static-links',r);assert r.returncode==0
    text=r.stdout+r.stderr
    assert not re.search(rb'(?:libpython|python3[0-9]+\.dll|ryupy\.cpython|libcoreclr|coreclr\.dll|hostfxr)',text,re.I)
    if not win:
        signo=invoke(['/usr/bin/codesign','--verify',p],top);raw(label+'-codesign',signo);assert signo.returncode==0
    return H(text)
def build_identity(out,stem,label):
    attempt,=(out/(stem+'.build')).glob('attempt-*');attempt=attempt.resolve(strict=True)
    project,=attempt.rglob('Host.csproj');host=project.parent;xml=ET.parse(project)
    name=xml.findtext('./PropertyGroup/AssemblyName') or ''
    assert name.startswith('RyuPyAotHost_') and xml.findtext('./PropertyGroup/PublishAot')=='true'
    refs=xml.findall('./ItemGroup/Reference/HintPath')
    def resolve(p):return (host/P(p)).resolve(strict=True)
    targets={P(n.text).name:resolve(n.text) for n in refs}
    assert len(refs)==2 and set(targets)=={stem+'.dll','RyuPy.Runtime.dll'} and all(p.is_relative_to(attempt) for p in targets.values())
    assert sha(targets['RyuPy.Runtime.dll'])==actual['runtime_sha']
    rsp,=attempt.rglob('*.ilc.rsp');host_dll=name+'.dll';ros={}
    for rawline in rsp.read_text(encoding='utf-8-sig').splitlines():
        s=rawline.strip();is_ref=s.startswith('-r:');candidate=P(s.removeprefix('-r:').strip('"'));key=candidate.name
        assert key.lower()!='ryupy.cpython.dll' and 'libpython' not in key.lower()
        if key not in targets and key!=host_dll:continue
        assert key not in ros and is_ref==(key in targets)
        p=resolve(candidate);assert p.is_relative_to(attempt)
        if key in targets:assert sha(p)==sha(targets[key])
        ros[key]={'sha256':sha(p),'relative':str(p.relative_to(attempt))}
    assert set(ros)=={*targets,host_dll} and (host/'sdk.version').read_text(encoding='utf-8-sig').strip()=='10.0.404',ros
    proof=receipts/label;proof.mkdir(exist_ok=True)
    shutil.copy2(rsp,proof/'actual-input.ilc.rsp');shutil.copy2(project,proof/'Host.csproj');shutil.copy2(targets[stem+'.dll'],proof/'actual-entry.dll')
    rep={'actual_inputs':ros,'rsp_sha':sha(rsp),'host_project_sha':sha(project),'actual_runtime_sha':actual['runtime_sha']}
    dump(label+'-ILC',rep);print('V28_CROSS_ACTUAL_ILC',rid,label,rep,flush=True)
    return rep
def verify_payload(dist,outer,replay,stem):
    nodes=sorted(dist.rglob('*'),key=lambda p:p.relative_to(dist).as_posix().encode())
    assert 1<=len(nodes)<=1000 and (dist/(stem+suffix)).is_file()
    replay.mkdir();rawpath=replay/'payload.raw'
    with rawpath.open('xb') as stream:
        name=(stem+suffix).encode();stream.write(b'RYUPYOF1'+struct.pack('<I',len(name))+name+struct.pack('<I',len(nodes)))
        for p in nodes:
            dir_=p.is_dir();meta=plain_stat(p,directory=dir_);name=p.relative_to(dist).as_posix().encode()
            assert p.suffix.lower() not in {'.py','.pyc','.pyo'} and 'libpython' not in p.name.lower()
            mode=(0o700 if dir_ else 0o600) if win else meta.st_mode&0o777
            stream.write(struct.pack('<I',len(name))+name+struct.pack('<BIQ',int(not dir_),mode,0 if dir_ else meta.st_size))
            if not dir_:
                with p.open('rb') as f:shutil.copyfileobj(f,stream,128*1024)
        stream.write(b'ENDOF001')
    for name in ('Pack.cs','Pack.csproj'):shutil.copyfile(root/'runtime/RyuPy.OneFile'/name,replay/name)
    r=invoke(['dotnet','run','--project','Pack.csproj','-c','Release','-p:BaseIntermediateOutputPath=obj-pack/','-p:ImportDirectoryBuildProps=false','-p:ImportDirectoryBuildTargets=false'],replay,env,180)
    assert r.returncode==0,receipt(r);br=replay/'payload.br';data=br.read_bytes()
    assert data and outer.read_bytes().count(data)==1
    return {'archive_sha256':sha(rawpath),'brotli_sha256':sha(br),'launcher_sha256':sha(outer),'nodes':len(nodes)}
def full_snapshot(folder):
    return {p.relative_to(folder).as_posix():{'dir':p.is_dir(),'mtime':None if p.is_dir() else p.stat().st_mtime_ns,'mode':p.stat().st_mode,'bytes':0 if p.is_dir() else p.stat().st_size,'sha256':None if p.is_dir() else sha(p)} for p in folder.rglob('*')}
def package_licenses(inv,expected):
    out={}
    for name,row in expected.items():
        paths=[p for p,v in inv.items() if v['sha256']==row['sha256'] and v['size']==row['size']]
        out[name]={**row,'actual_dist_matching_files':paths,'present':bool(paths)}
    return out
def build_arm(case,label,entry,incs,mode,extra=(),expected_licenses=None,legacy=False):
    stem=entry.stem;src=entry.parent;out=src/('o'+str(len(list(src.glob('o*')))))
    assert not out.exists()
    if legacy:cmd=[cli,'--native','build',entry,'--onefile' if mode=='onefile' else '--aot']
    else:cmd=[cli,'--native',entry,'--onefile' if mode=='onefile' else '--standalone']
    cmd.extend(['-o',out,*[v for p in incs for v in ('-I',p)],*extra])
    r=invoke(cmd,src,env,1200);raw(label+'-build',r);print('V28_CROSS_BUILD',rid,label,receipt(r),flush=True)
    rep={'label':label,'mode':mode,'build':receipt(r),'qualified':False}
    if r.returncode:
        rep['no_native_output']=not (out/(stem+('.onefile' if mode=='onefile' else '.dist'))/(stem+suffix)).exists()
        return rep
    dist=out/(stem+'.dist');canonical=mode!='onefile'
    m,inv=tree_inventory(dist,stem,canonical)
    rep.update({'ilc':build_identity(out,stem,label),'inventory':inv,'manifest':m,'package_license_evidence':package_licenses(inv,expected_licenses or {})})
    rep['inner_static_links_sha']=static_links(dist/(stem+suffix),label+'-inner')
    if mode=='onefile':
        bundle=out/(stem+'.onefile');outer=bundle/(stem+suffix)
        assert list(bundle.iterdir())==[outer] and outer.is_file();image_header(outer,rid)
        rep['outer_static_links_sha']=static_links(outer,label+'-outer')
        rep['payload']=verify_payload(dist,outer,src/('replay'+str(len(list(src.glob('replay*'))))),stem)
    rep.update({'output_root':out,'dist':dist,'entry_name':stem+suffix,'cmd':cmd})
    dump(label+'-pre-move',rep)
    return rep
def move_arm(case,rep):
    if 'dist' not in rep:return
    dest=case/('移 '+rep['label']);stem=rep['entry_name'].removesuffix(suffix) if win else rep['entry_name']
    if rep['mode']=='onefile':
        bundle=rep['output_root']/(stem+'.onefile');shutil.move(bundle,dest)
        assert list(dest.iterdir())==[dest/rep['entry_name']] and sha(dest/rep['entry_name'])==rep['payload']['launcher_sha256']
    else:
        shutil.move(rep['dist'],dest);assert tree_inventory(dest,stem,True)==(rep['manifest'],rep['inventory'])
    image_header(dest/rep['entry_name'],rid)
    if not win:
        r=invoke(['/usr/bin/codesign','--verify',dest/rep['entry_name']],case);raw(rep['label']+'-moved-sign',r);assert r.returncode==0
    rep['moved']=dest
# Optional own-child Windows loader observer only. If unsupported, never elevate or retry other access paths.
loader=None;loader_build=None
if win:
    d=top/'ld';d.mkdir();loader=d/'own-loader.exe'
    cl=invoke(['cl.exe','/nologo','/std:c++17','/EHsc','/O2','/W4',harness/'own_loader.cpp','/Fe'+str(loader)],d,env,120)
    loader_build=receipt(cl);raw('own-loader-build',cl)
    if cl.returncode or not loader.is_file():loader=None
    print('WINDOWS_OWN_CHILD_LOADER_BUILD',loader_build,flush=True)
def normal_path(s):
    if win:
        if s.startswith('\\\\?\\UNC\\'):s='\\\\'+s[8:]
        elif s.startswith('\\\\?\\'):s=s[4:]
        return os.path.normcase(os.path.abspath(s))
    return os.path.realpath(s)
def path_below(p,base):
    try:return os.path.commonpath([normal_path(p),normal_path(str(base))])==normal_path(str(base))
    except ValueError:return False
def trace_run(case,rep,oracle,sqlite=False):
    label=rep['label'];dest=rep['moved'];exe=dest/rep['entry_name']
    cwd=case/('trace-cwd-'+label);cwd.mkdir();tmp=case/('trace-tmp-'+label);e=clean(cwd/'home',tmp)
    e.update(PYTHONHOME=str(case/'absent-python'),DOTNET_ROOT=str(case/'absent-dotnet'))
    args=['seed'] if sqlite else []
    log=receipts/(label+'-loader.tsv')
    if win:
        if loader is None:return {'qualified':False,'reason':'own-child-loader-not-available','build':loader_build}
        r=invoke([loader,log,exe,*args],cwd,e,420);raw(label+'-traced',r)
        if not log.is_file():return {'qualified':False,'reason':'no-loader-receipt','trace_exit':receipt(r)}
        rows=[x.split('\t',2) for x in log.read_text(encoding='utf-8').splitlines()]
        if not rows or any(len(x)!=3 for x in rows) or rows[-1][1]!='COMPLETE' or any(x[1]=='ERROR' for x in rows):return {'qualified':False,'reason':'own-child-event-incomplete','trace_exit':receipt(r)}
        if not eq(r,oracle):return {'qualified':False,'reason':'traced-stream-mismatch','trace_exit':receipt(r)}
        creates={p:s for p,k,s in rows if k=='CREATE'};loads=[(p,s) for p,k,s in rows if k=='LOAD']
        rootrows=[(p,s) for p,k,s in rows if k=='ROOT']
        if len(rootrows)!=1 or rootrows[0][0] not in creates:return {'qualified':False,'reason':'root-create-identity-missing'}
        rootpid=rootrows[0][0]
    else:
        e['DYLD_PRINT_LIBRARIES']='1';r=invoke([exe,*args],cwd,e,420);raw(label+'-traced',r);log.write_bytes(r.stderr)
        if (r.returncode,r.stdout)!=(oracle.returncode,oracle.stdout) or not r.stderr:return {'qualified':False,'reason':'dyld-unavailable-or-stream-mismatch','trace_exit':receipt(r)}
        loads=[];delayed=[];unknown=[]
        for line in r.stderr.decode('utf-8').splitlines():
            m=re.fullmatch(r'dyld\[(\d+)\]: <([0-9A-Fa-f]{8}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{12})> (/[^\r\n\t]+)',line)
            n=re.fullmatch(r'dyld\[(\d+)\]: move loaded to delayed: ([A-Za-z0-9_.$+ -]+)',line)
            if m:loads.append((m[1],m[3]))
            elif n:delayed.append((n[1],n[2]))
            else:unknown.append(line)
        if unknown:return {'qualified':False,'reason':'unexpected-dyld-format','trace_exit':receipt(r),'unknown_count':len(unknown),'first_unparsed':unknown[0][:300]}
        if any(re.search(r'libpython|python3[0-9]+\.dll|ryupy\.cpython|libcoreclr|coreclr\.dll|hostfxr',name,re.I) for _,name in delayed):return {'qualified':False,'reason':'forbidden delayed name','trace_exit':receipt(r)}
        creates={};target_pids={p for p,n in loads if normal_path(n)==normal_path(str(exe))}
        if len(target_pids)!=1:return {'qualified':False,'reason':'no unique actual target image event','trace_exit':receipt(r),'loaded_count':len(loads),'delayed_count':len(delayed)}
        rootpid=next(iter(target_pids))
        if rep['mode']=='onefile':
            inner_pids={p for p,n in loads if path_below(n,tmp) and P(n).name==rep['entry_name']}
            if len(inner_pids)!=1 or rootpid in inner_pids:return {'qualified':False,'reason':'no unique actual inner image event','trace_exit':receipt(r),'loaded_count':len(loads),'delayed_count':len(delayed)}
    # Any confirmed forbidden module is a real red, not treated as absent. Unresolved event
    # paths are reported explicitly and cannot prove that an inaccessible module is absent.
    known=[(pid,p) for pid,p in loads if not p.startswith('<')]
    unresolved=len(loads)-len(known)
    owned_sql=[(pid,p) for pid,p in known if P(p).name.lower()==library.lower()]
    forbidden=[(pid,p) for pid,p in known if re.search(r'libpython|python3[0-9]+\.dll|ryupy\.cpython|libcoreclr|coreclr\.dll|hostfxr',p,re.I)]
    matches=[]
    if sqlite:
        for pid,p in owned_sql:
            if rep['mode']=='standalone':
                if normal_path(p)==normal_path(str(dest/'internal'/library)):matches.append((pid,p))
            elif path_below(p,tmp):
                matches.append((pid,p))
    pids=sorted({pid for pid,_ in loads})
    # OneFile self-extraction must actually run child. The launcher is not the inner SQLite process.
    count_ok=len(pids)>=2 if rep['mode']=='onefile' else len(pids)==1
    actual_path_ok=not sqlite or (len(matches)==1 and len(owned_sql)==1 and (rep['mode']=='standalone' or matches[0][0]!=rootpid))
    trace={'qualified':not forbidden and bool(known) and count_ok and actual_path_ok and not list(tmp.iterdir()),'loaded_paths_recorded':len(known),'unresolved_loader_events':unresolved,'pids':pids,'root_pid':rootpid,'actual_sqlite_paths':owned_sql,'expected_sqlite_path_match':actual_path_ok,'forbidden':forbidden,'temp_empty':not list(tmp.iterdir()),'trace_sha':sha(log)}
    if win and unresolved:trace['qualification_limitation']='some loader events had no readable path; forbidden-module absence not complete';trace['qualified']=False
    if sqlite:assert db_records(cwd/'portable.sqlite3')==seed_rows
    return trace
def normal_run(case,rep,oracle,sqlite=False,append_oracle=None):
    if 'moved' not in rep:return rep
    label=rep['label'];dest=rep['moved'];exe=dest/rep['entry_name'];stem=rep['entry_name'].removesuffix(suffix) if win else rep['entry_name']
    cwd=case/('run-'+label);cwd.mkdir();tmp=case/('tmp-'+label);e=clean(cwd/'home',tmp)
    e.update(PYTHONHOME=str(case/'absent-python'),DOTNET_ROOT=str(case/'absent-dotnet'))
    r=invoke([exe,*(['seed'] if sqlite else [])],cwd,e,420);raw(label+'-run',r)
    rep['normal_output']=receipt(r);rep['matches_CP']=eq(r,oracle)
    if sqlite and rep['matches_CP']:
        assert db_records(cwd/'portable.sqlite3')==seed_rows
        nextcwd=case/('append-'+label);nextcwd.mkdir()
        shutil.move(cwd/'portable.sqlite3',nextcwd/'portable.sqlite3')
        assert not (cwd/'portable.sqlite3').exists()
        q=invoke([exe,'append'],nextcwd,e,420);raw(label+'-append',q);rep['append_output']=receipt(q)
        rep['append_matches_CP']=eq(q,append_oracle) and db_records(nextcwd/'portable.sqlite3')==all_rows
    if rep['mode']=='standalone':rep['after_inventory_unchanged']=tree_inventory(dest,stem,True)==(rep['manifest'],rep['inventory'])
    else:rep['after_inventory_unchanged']=list(dest.iterdir())==[exe] and sha(exe)==rep['payload']['launcher_sha256']
    rep['temp_empty']=not list(tmp.iterdir())
    if rep['matches_CP']:
        try:rep['actual_loader']=trace_run(case,rep,oracle,sqlite)
        except Exception as ex:rep['actual_loader']={'qualified':False,'reason':str(ex)}
    rep['semantic_pass']=rep['matches_CP'] and (not sqlite or rep.get('append_matches_CP')) and rep['after_inventory_unchanged'] and rep['temp_empty']
    rep['delivery_pass']=rep['semantic_pass'] and rep.get('actual_loader',{}).get('qualified',False) and all(x['present'] for x in rep['package_license_evidence'].values())
    print('V28_CROSS_MOVED',rid,label,json.dumps({k:v for k,v in rep.items() if k not in ('manifest','inventory','cmd','output_root','dist')},ensure_ascii=False,default=str),flush=True)
    dump(label+'-final',rep)
    return rep
def rollback_control(case,rep,entry,site,anchor,request):
    # Scope/unsafe request and prior owned publication unchanged. Only own scratch.
    before=full_snapshot(rep['dist']);stem=entry.stem
    bad=entry.parent/'bad.json';bad.write_text(json.dumps({'schema_version':1,'modules':[{'module':anchor,'files':['../escape']}]}),encoding='utf-8')
    cmd=[cli,'--native',entry,'--standalone','-o',rep['output_root'],'-I',site,'--include-module',anchor,'--resources',bad]
    r=invoke(cmd,entry.parent,env,300);raw('resource-invalid-rebuild',r)
    bad_rejected=r.returncode!=0 and not r.stdout and '资源路径包含空/相对/过长分量'.encode() in r.stderr and full_snapshot(rep['dist'])==before
    marker=rep['dist']/'foreign-test.txt';marker.write_bytes(b'own foreign mutation sentinel')
    changed=full_snapshot(rep['dist'])
    r2=invoke(rep['cmd'],entry.parent,env,300);raw('resource-old-owner-refusal',r2)
    owner_rejected=r2.returncode!=0 and not r2.stdout and '已有dist内容/权限被修改'.encode() in r2.stderr and full_snapshot(rep['dist'])==changed
    marker.unlink();restored=full_snapshot(rep['dist'])==before
    no=entry.parent/'scope-bad'
    r3=invoke([cli,'--native',entry,'--onefile','--resources',request,'-I',site,'--include-module',anchor,'-o',no],entry.parent,env,90);raw('direct-onefile-resource-refusal',r3)
    scope_rejected=r3.returncode!=0 and not no.exists() and '--resources 应用入口仅支持'.encode() in r3.stderr
    report={'invalid_resource_rollback':bad_rejected,'old_foreign_file_preserved':owner_rejected,'original_dist_restored':restored,'direct_onefile_resource_scope_refused':scope_rejected,'invalid':receipt(r),'owner':receipt(r2),'scope':receipt(r3)}
    print('V28_CROSS_ROLLBACK_SCOPE',rid,report,flush=True);dump('rollback-scope',report)
    return all([bad_rejected,owner_rejected,restored,scope_rejected])
def sorted_source(src):
    _,rows=load_inputs(root);row=next(v for v in rows if v['id']=='sortedcontainers');name,ver=row['pypi'],row['version'];assert (name,ver)==('sortedcontainers','2.4.0')
    lock=next(x.split('\t') for x in (root/'tests/projects/lock.tsv').read_text(encoding='utf-8').splitlines() if x.startswith(name+'\t'+ver+'\t'))
    _,_,archive,digest,url=lock;assert digest=='25caa5a06cc30b6b83d11423433f65d1f9d76c4c6a0c90e3379eaa43b9bfdb88' and urlparse(url).hostname=='files.pythonhosted.org'
    locked=src/'locked';(locked/'_dist').mkdir(parents=True);local=locked/'_dist'/archive;assert fetch_projects.download(url,local)==digest
    repo=locked/(name+'-'+ver);fetch_projects.extract(local,repo);audit_sources(root,locked,[row]);incs=source_dirs([row],locked)
    # Exact original verified archive root, not the extraction wrapper nor PYTHONPATH/src.
    licenses={}
    with tarfile.open(local) as tf:
        members=tf.getmembers();topnames=set()
        for m in members:
            p=pathlib.PurePosixPath(m.name);assert m.name and not p.is_absolute() and '..' not in p.parts and p.parts
            topnames.add(p.parts[0])
        assert topnames=={name+'-'+ver},topnames
        chosen=[m for m in members if m.isfile() and len(pathlib.PurePosixPath(m.name).parts)==2 and pathlib.PurePosixPath(m.name).name.lower().startswith(('license','notice','copying'))]
        assert chosen and len({m.name for m in chosen})==len(chosen)
        for m in chosen:
            data=tf.extractfile(m).read();p=repo.joinpath(*pathlib.PurePosixPath(m.name).parts);plain_stat(p)
            assert data and p.read_bytes()==data and len(data)==m.size
            licenses[m.name]={'sha256':H(data),'size':len(data)}
    assert licenses;dump('sortedcontainers-source',{'archive_sha':digest,'archive_top_root':name+'-'+ver,'licenses':licenses})
    print('V28_SORTED_ORIGINAL_SDIST_LICENSES',rid,digest,licenses,flush=True)
    return incs,licenses
def run_case(kind):
    case=top/({'sortedcontainers':'s','sqlite':'q','pyfiglet':'f'}[kind]);case.mkdir();src=case/'src';src.mkdir()
    if kind=='sortedcontainers':
        orig=root/'tests/projects/entries/sortedcontainers_sample.py';incs,licenses=sorted_source(src)
    elif kind=='sqlite':
        orig=root/'tests/aot/sqlite3/portable.py';incs=[];licenses={}
    else:
        orig=root/'tests/projects/entries/pyfiglet_sample.py';site,anchor,files,wheel=download_install('pyfiglet',src);incs=[site];licenses=wheel['license_files']
    entry=src/orig.name;entry.write_bytes(orig.read_bytes());assert sha(entry)==sha(orig)
    oracle=dual_cp(case,entry,incs,'seed' if kind=='sqlite' else None);append_oracle=None
    if kind=='sqlite':
        for ver in cpbins:assert db_records(case/('cp-'+ver)/'portable.sqlite3')==seed_rows
        append_oracle=dual_cp(case,entry,incs,'append')
        for ver in cpbins:assert db_records(case/('cp-'+ver)/'portable.sqlite3')==all_rows
    arms=[]
    if kind=='pyfiglet':
        request=src/'resources.json';request.write_text(json.dumps({'schema_version':1,'modules':[{'module':'pyfiglet','files':[]},{'module':anchor,'files':files}]}),encoding='utf-8')
        declared=['--include-module',anchor,'--resources',request]
        specs=[('figlet-direct','standalone',declared,False),('figlet-legacy-onefile','onefile',declared,True),('figlet-default-negative','standalone',[],False)]
    else:specs=[(kind+'-direct','standalone',[],False),(kind+'-onefile','onefile',[],False)]
    errors=[];rollback=True
    for label,mode,extra,legacy in specs:
        try:
            rep=build_arm(case,label,entry,incs,mode,extra,licenses,legacy);arms.append(rep)
            if 'dist' in rep and kind=='pyfiglet' and 'negative' not in label:
                pref='internal/' if mode=='standalone' else '_internal/'
                for path,data in wheel['selected'].items():
                    deployed=pref+'resources/v1/modules/'+path
                    item=rep['inventory'].get(deployed);assert item and item['role']=='declared_resource' and item['sha256']==data['sha256'] and item['size']==data['size'],(label,deployed,item)
                    matching=[x for x in rep['manifest'].get('resources',[]) if x['relative_path']==deployed]
                    assert len(matching)==1 and matching[0]['size']==data['size']
                    owners=[x for x in rep['manifest'].get('module_locations',[]) if x['module_id'] in matching[0]['consumer_module_ids']]
                    assert len(owners)==1 and owners[0]['module_name']==anchor
            if 'dist' in rep and label=='figlet-direct':rollback=rollback_control(case,rep,entry,site,anchor,request)
            move_arm(case,rep)
        except Exception as ex:
            import traceback;traceback.print_exc();errors.append({'label':label,'stage':'build/inventory/ILC/move','reason':str(ex)})
    if kind=='pyfiglet':
        assert all(sha(site/path)==data['sha256'] for path,data in wheel['selected'].items())
        assert sha(site/(wheel['distribution']+'/RECORD'))==wheel['installed_record_sha256']
    shutil.rmtree(src);assert not src.exists() and not entry.exists() and not any(P(p).exists() for p in incs)
    for rep in arms:
        try:
            normal_run(case,rep,oracle,kind=='sqlite',append_oracle)
        except Exception as ex:
            import traceback;traceback.print_exc();errors.append({'label':rep['label'],'stage':'moved-run','reason':str(ex)})
    if kind=='sqlite':
        rep=next((x for x in arms if x['label']=='sqlite-direct' and 'moved' in x),None)
        if rep:
            neg=case/'missing-lib';shutil.copytree(rep['moved'],neg)
            (neg/'internal'/library).unlink()
            cwd=case/'missing-cwd';cwd.mkdir();e=clean(cwd/'home',cwd/'tmp')
            r=invoke([neg/rep['entry_name'],'seed'],cwd,e);raw('sqlite-missing-native',r)
            test=(r.returncode,r.stdout,r.stderr)==(23,('sqlite native dependency missing'+os.linesep).encode(),b'') and not (cwd/'portable.sqlite3').exists()
            dump('sqlite-missing-native',{'passed':test,**receipt(r)});print('V28_CROSS_MISSING_NATIVE',rid,test,receipt(r),flush=True)
            if not test:errors.append({'label':'sqlite-missing-native','stage':'negative','reason':receipt(r)})
        else:errors.append({'label':'sqlite-missing-native','stage':'negative','reason':'no actual moved standalone'})
    if kind=='pyfiglet':
        negative=next((x for x in arms if x['label']=='figlet-default-negative'),{})
        default_boundary=negative.get('normal_output',{}).get('exit')==1 and 'ModuleNotFoundError' in negative.get('normal_output',{}).get('error','') and 'pyfiglet.fonts' in negative.get('normal_output',{}).get('error','') and not negative.get('matches_CP')
        if not default_boundary:errors.append({'label':'figlet-default-negative','stage':'old-negative','reason':negative.get('normal_output',negative.get('build'))})
        if not rollback:errors.append({'label':'figlet-direct','stage':'rollback-scope','reason':'prior publication not proven unchanged or scope not refused'})
    positives=[x for x in arms if 'negative' not in x['label']]
    summary={'kind':kind,'source_removed':True,'arms':arms,'errors':errors,'semantic_pass':len(positives)==2 and all(x.get('semantic_pass') for x in positives) and not errors,'delivery_pass':len(positives)==2 and all(x.get('delivery_pass') for x in positives) and not errors}
    dump(kind+'-summary',summary)
    return summary
results={};frontiers=[]
for kind in ('sortedcontainers',):
    try:results[kind]=run_case(kind)
    except Exception as ex:
        import traceback;traceback.print_exc();frontiers.append({'kind':kind,'reason':str(ex)})
summary={'rid':rid,'product':BASE,'tree':TREE,'semantic':{k:v['semantic_pass'] for k,v in results.items()},'delivery':{k:v['delivery_pass'] for k,v in results.items()},'frontiers':frontiers,'no_clean_machine_claim':True,'no_speed_claim':True}
dump('summary',summary);print('V28_CROSS_FINAL',json.dumps(summary,ensure_ascii=False),flush=True)
assert len(results)==1 and not frontiers and all(v['semantic_pass'] for v in results.values()) and all(v['delivery_pass'] for v in results.values()),summary
