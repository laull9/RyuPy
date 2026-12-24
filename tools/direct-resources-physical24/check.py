"""Exact direct application declared resource candidate; original wheel baseline retained.
CPython is only the reference, not a RyuPy execution provider."""
import base64,csv,hashlib,io,json,os,pathlib,platform,re,shutil,sqlite3,stat,struct,subprocess as sp,sys,time,urllib.request,zipfile
from urllib.parse import urlparse
P=pathlib.Path
root=P.cwd().resolve()
sys.path[:0]=[str(root/'tests'),str(root/'tests/aot')]
from manifest_verify import image_header,no_duplicate_keys
from manifest_files import check_artifacts
from application_layout import application_layout
BASE=os.environ['BASE'];TREE=os.environ['TREE']
assert sys.platform=='linux' and platform.machine()=='x86_64'
top=P(os.environ['WORKROOT'])/'direct-resource-physical';top.mkdir()
receipts=top.parent/'direct-resource-receipts';receipts.mkdir()
cli=root/'target/release/ryupy'
env={k:v for k,v in os.environ.items() if not k.startswith(('RYUPY_','DOTNET_EventPipe','PYTHONWARNINGS','PYTHONPATH','LD_DEBUG','LD_LIBRARY_PATH'))}
env.update(PYTHONHASHSEED='0',PYTHON_COLORS='0',PYTHONDONTWRITEBYTECODE='1',PYTHONTZPATH='')
def invoke(cmd,cwd,e=env,limit=300):return sp.run(cmd,cwd=cwd,env=e,capture_output=True,timeout=limit)
def good(cmd,cwd,e=env,limit=300):
    p=invoke(cmd,cwd,e,limit)
    assert p.returncode==0,(str(cmd),p.stderr.decode('utf-8','backslashreplace')[-2000:])
    return p.stdout
def H(b):return hashlib.sha256(b).hexdigest()
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def receipt(r):return {'exit':r.returncode,'stdout_B':len(r.stdout),'stdout_sha':H(r.stdout),'stderr_B':len(r.stderr),'stderr_sha':H(r.stderr),'stdout':r.stdout.decode('utf-8','backslashreplace')[-1500:],'error':r.stderr.decode('utf-8','backslashreplace')[-3000:]}
def eq(a,b):return (a.returncode,a.stdout,a.stderr)==(b.returncode,b.stdout,b.stderr)
def dump(name,value):
    (receipts/(name+'.json')).write_text(json.dumps(value,ensure_ascii=False,indent=2,sort_keys=True)+'\n',encoding='utf-8')
assert good(['git','rev-parse','HEAD'],root).strip().decode()==BASE
assert good(['git','rev-parse','HEAD^{tree}'],root).strip().decode()==TREE
assert not good(['git','status','--porcelain','--untracked-files=no'],root).strip()
assert good(['dotnet','--version'],root).strip()==b'10.0.404'
cpbins={'3.12.13':P(sys.executable).resolve(),'3.9.25':P(os.environ['CP39']).resolve()}
for v,p in cpbins.items():
    assert good([p,'-IS','-c','import platform,sys;print(sys.implementation.name,platform.python_version())'],top).strip().decode()=='cpython '+v
# The hashes and files.pythonhosted.org archive paths are fixed from the two official PyPI release pages.
WHEELS={
    'pyfiglet':('1.0.2','pyfiglet-1.0.2-py3-none-any.whl','889b351d79c99e50a3f619c8f8e6ffdb27fd8c939fc43ecbd7559bd57d5f93ea','1a03bef6fff907e212d67a0003f8ea4819307bba91b2856074a0763dd483ccc4','pyfiglet.fonts',['standard.flf']),
    'tzdata':('2025.2','tzdata-2025.2-py2.py3-none-any.whl','1a403fada01ff9221ca8044d701868fa132215d84beb92242d9acd2147f667a8','5c23c7abc0ca0a1526a0774eca151daeb8de62ec457e77262b66b359c3c7679e','tzdata.zoneinfo',['UTC','Europe/London']),
}
TZ_ENTRY="""import tzdata
from importlib.resources import files

data = files("tzdata.zoneinfo").joinpath("UTC").read_bytes()
other = files("tzdata.zoneinfo").joinpath("Europe").joinpath("London").read_bytes()
print(tzdata.IANA_VERSION, len(data), data[:5])
print(len(other), other[:5])
"""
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
def clean(home,tmp):
    home.mkdir(exist_ok=True);tmp.mkdir(exist_ok=True)
    return {'PATH':'','HOME':str(home),'TMPDIR':str(tmp),'TEMP':str(tmp),'TMP':str(tmp),'LC_ALL':'C.UTF-8','PYTHONUTF8':'1','PYTHONHASHSEED':'0','PYTHON_COLORS':'0','PYTHONDONTWRITEBYTECODE':'1','PYTHONTZPATH':''}
def strict_inventory(d,stem):
    lay=application_layout(d,require_canonical=True);lay.check_public_root(d/stem)
    m=json.loads(lay.manifest.read_text(),object_pairs_hook=no_duplicate_keys)
    assert lay.entry_kind=='native_aot' and lay.entry_name==stem
    files=check_artifacts(d,m['artifacts'],lay.relative_manifest,allow_omitted=True)
    disk={}
    for p in d.rglob('*'):
        assert not p.is_symlink(),p
        if p.is_file():disk[p.relative_to(d).as_posix()]=p
        else:assert p.is_dir()
    assert set(disk)==set(files),(set(disk)-set(files),set(files)-set(disk))
    roles={a['relative_path']:a['role'] for a in m['artifacts']};roles[lay.relative_manifest]='artifact_manifest_self'
    result={name:{'size':p.stat().st_size,'sha256':sha(p),'role':roles[name]} for name,p in files.items()}
    assert m['target']['rid']=='linux-x64' and m['toolchain']['sdk_version']=='10.0.404' and m['kind']=='ryupy-native-aot-artifact'
    assert not any(P(n).name=='cpython-provider.json' or 'libpython' in n.lower() or P(n).suffix in ('.py','.pyc','.dll') for n in result)
    assert result['internal/libe_sqlite3.so']['role']=='runtime_native_dependency'
    assert result['internal/ThirdPartyNotices.sqlite3.txt']['role']=='runtime_dependency_license'
    return m,result
def run_direct(exe,cwd,tmp,audit,args=(),loaders=1):
    cwd.mkdir();audit.mkdir();e=clean(cwd/'home',tmp)
    e.update(PYTHONHOME='/absent',PYTHONPATH='/absent',DOTNET_ROOT='/absent',LD_DEBUG='libs',LD_DEBUG_OUTPUT=str(audit/'ld'))
    r=invoke([exe,*args],cwd,e)
    ld=sorted(audit.glob('ld.*'));assert len(ld)==loaders and all(p.stat().st_size>0 for p in ld),(audit,ld)
    data=b''.join(p.read_bytes() for p in ld)
    assert b'transferring control:' in data and not re.search(rb'libpython|RyuPy[.]CPython|libcoreclr|libhostfxr',data,re.I)
    assert not list(tmp.iterdir()),'standalone run left temporary data'
    return r,{'loader_sha256':H(data),'loader_count':len(ld),'tmp_empty':True}

def full_snapshot(folder):
    return {p.relative_to(folder).as_posix():(stat.S_IMODE(p.stat().st_mode),p.stat().st_mtime_ns,sha(p) if p.is_file() else None) for p in [folder,*folder.rglob('*')]}

def verify_old_dist_survives(direct,entry,site,anchor,files,request,out,dist,m,inventory,src):
    # The failed builds touch only this private test output; the previously published real
    # resource application must remain byte-, permission-, and timestamp-identical.
    before=full_snapshot(dist);stem=entry.stem
    base=[*direct,'-o',out,'-I',site,'--include-module',anchor]
    reports=[]
    for name,command in [
        ('wrong_provider',[cli,entry,'--standalone','--resources',request]),
        ('implicit_onefile',[cli,'--native',entry,'--resources',request]),
        ('explicit_onefile',[cli,'--native',entry,'--onefile','--resources',request]),
        ('wrong_jit',[cli,'--native',entry,'--mode','jit','--resources',request]),
        ('root_option_legacy',[cli,'--native','--resources',request,'build',entry,'--aot']),
        ('unproved_owner',[*direct,'--resources',request,'--instance-module','pkg']),
        ('unproved_package',[*direct,'--resources',request,'--native-aot-package','--instance-module','pkg']),
        ('unproved_symbol',[*direct,'--resources',request,'--onefile-symbols','detached']),
    ]:
        reject=src/('reject-'+name)
        q=invoke([*command,'-o',reject],src)
        assert q.returncode!=0 and not reject.exists(),(name,receipt(q))
        reports.append({'case':name,'receipt':receipt(q),'no_output':True})
    for name,filename,token in [('bad_path','../escape','资源路径包含'),('python_source','__init__.py','不能部署Python源码')]:
        wrong=src/(name+'.json')
        wrong.write_text(json.dumps({'schema_version':1,'modules':[{'module':anchor,'files':[filename]}]}))
        p=invoke([*base,'--resources',wrong],src)
        assert p.returncode!=0 and token in p.stderr.decode('utf-8','backslashreplace'),(name,receipt(p))
        assert strict_inventory(dist,stem)==(m,inventory) and full_snapshot(dist)==before
        reports.append({'case':name,'receipt':receipt(p),'old_dist_exact':True})
    # Real late publication failure: a competing creator reserves the new attempt's actual
    # rollback destination while ILC is running. No fault hook, no changes to the old dist.
    build=out/(stem+'.build');old_attempts=set(build.glob('attempt-*'))
    proc=sp.Popen([*base,'--resources',request],cwd=src,env=env,stdout=sp.PIPE,stderr=sp.PIPE)
    injected=None
    try:
        deadline=time.monotonic()+120
        while time.monotonic()<deadline and proc.poll() is None:
            extra=set(build.glob('attempt-*'))-old_attempts
            if len(extra)==1:
                attempt,=extra
                if (attempt/'ryupy-aot-0/host/Host.csproj').is_file():
                    occupied=attempt/'previous-dist'
                    occupied.mkdir()
                    marker=occupied/'unowned.txt'
                    marker.write_bytes(b'competing reservation\n')
                    injected=(attempt,marker)
                    break
            time.sleep(.025)
        outb,errb=proc.communicate(timeout=1200)
    finally:
        if proc.poll() is None:proc.terminate();proc.wait(timeout=30)
    p=sp.CompletedProcess(proc.args,proc.returncode,outb,errb)
    assert injected is not None and p.returncode!=0 and '无法暂存旧dist' in errb.decode('utf-8','backslashreplace'),receipt(p)
    attempt,marker=injected
    assert marker.read_bytes()==b'competing reservation\n'
    candidate=attempt/'dist-candidate';assert candidate.is_dir() and (candidate/stem).is_file()
    candidate_manifest,candidate_inventory=strict_inventory(candidate,stem)
    resource='internal/resources/v1/modules/'+anchor.replace('.','/')+'/'+files[0]
    assert candidate_inventory[resource]['sha256']==inventory[resource]['sha256']
    rsp,=list(attempt.rglob('*.ilc.rsp'))
    assert stem.encode()+b'.dll' in rsp.read_bytes()
    assert strict_inventory(dist,stem)==(m,inventory) and full_snapshot(dist)==before
    reports.append({'case':'actual_late_publish_failure','receipt':receipt(p),'old_dist_exact':True,'candidate_kept':True,'actual_ILC_rsp_sha':sha(rsp),'competing_marker_kept':True})
    print('DIRECT_RESOURCES_REJECTED_REBUILDS',json.dumps(reports,ensure_ascii=False),flush=True)
    return reports

def dbcheck(cwd):
    path=cwd/'portable.sqlite3';assert path.is_file()
    with sqlite3.connect(path) as db:
        assert db.execute('select * from records order by id').fetchall()==[(1,'原目录',b'\x00\xff'),(2,'待搬迁',b'abc')]

def verify_payload(dist,outer,replay,stem):
    assert dist.is_dir() and not dist.is_symlink() and outer.is_file() and not outer.is_symlink()
    nodes=sorted(dist.rglob('*'),key=lambda p:p.relative_to(dist).as_posix().encode())
    assert 1<=len(nodes)<=100 and (dist/stem).is_file()
    replay.mkdir();raw=replay/'payload.raw'
    with raw.open('xb') as stream:
        name=stem.encode()
        stream.write(b'RYUPYOF1'+struct.pack('<I',len(name))+name+struct.pack('<I',len(nodes)))
        for p in nodes:
            assert not p.is_symlink() and (p.is_file() or p.is_dir())
            assert p.suffix.lower() not in {'.py','.pyc','.pyo'} and 'libpython' not in p.name.lower()
            name=p.relative_to(dist).as_posix().encode()
            stream.write(struct.pack('<I',len(name))+name)
            data=p.read_bytes() if p.is_file() else b''
            stream.write(struct.pack('<BIQ',int(p.is_file()),p.stat().st_mode&0o777,len(data)))
            stream.write(data)
        stream.write(b'ENDOF001')
    for name in ('Pack.cs','Pack.csproj'):
        shutil.copyfile(root/'runtime/RyuPy.OneFile'/name,replay/name)
    good(['dotnet','run','--project','Pack.csproj','-c','Release','-p:BaseIntermediateOutputPath=obj-pack/','-p:ImportDirectoryBuildProps=false','-p:ImportDirectoryBuildTargets=false'],replay,env,180)
    br=replay/'payload.br';payload=br.read_bytes()
    assert payload and outer.read_bytes().count(payload)==1
    return {'archive_sha256':sha(raw),'brotli_sha256':sha(br),'launcher_sha256':sha(outer),'nodes':len(nodes)}

def verify_existing_delivery():
    case=top/'ordinary-sqlite';case.mkdir();src=case/'src';src.mkdir()
    source=root/'tests/aot/sqlite3/portable.py';entry=src/source.name;entry.write_bytes(source.read_bytes());stem=entry.stem
    refs={}
    for ver,cp in cpbins.items():
        cwd=case/('cp-'+ver);cwd.mkdir()
        p=invoke([cp,'-SB',entry,'seed'],cwd,clean(cwd/'home',cwd/'tmp'))
        assert p.returncode==0 and not p.stderr;dbcheck(cwd);refs[ver]=p
    assert eq(*refs.values());ref=refs['3.12.13']
    summary={'oracle':receipt(ref),'source_sha256':sha(entry),'arms':{}}
    moved=[]
    for label,flags in [('standalone',['--standalone']),('onefile',['--onefile'])]:
        out=src/('out-'+label)
        p=invoke([cli,'--native',entry,*flags,'-o',out],src,env,1200)
        print('DIRECT_RESOURCE_OLD_SMOKE_BUILD',label,receipt(p),flush=True);assert p.returncode==0
        dist=out/(stem+'.dist');image_header(dist/stem,'linux-x64')
        rsp,=list((out/(stem+'.build')).rglob('*.ilc.rsp'))
        assert stem.encode()+b'.dll' in rsp.read_bytes()
        rr,=[P(line.strip()[3:].strip('"')) for line in rsp.read_text(encoding='utf-8-sig').splitlines() if line.strip().startswith('-r:') and P(line.strip()[3:].strip('"')).name=='RyuPy.Runtime.dll']
        assert sha(rr)==runtime_sha
        rep={'actual_ILC_rsp_sha':sha(rsp),'runtime_sha':runtime_sha}
        dest=case/('搬迁 '+label)
        if label=='standalone':
            m,inventory=strict_inventory(dist,stem)
            assert not m.get('resources') and any(P(n).suffix=='.dbg' for n in inventory)
            rep['inventory']=inventory
            shutil.move(dist,dest)
        else:
            bundle=out/(stem+'.onefile');outer=bundle/stem
            assert list(bundle.iterdir())==[outer]
            image_header(outer,'linux-x64')
            m=json.loads((dist/'ryupy-artifact.json').read_text(),object_pairs_hook=no_duplicate_keys)
            assert m['kind']=='ryupy-native-aot-artifact' and m['target']['rid']=='linux-x64' and not m.get('resources')
            rep['onefile_payload']=verify_payload(dist,outer,src/'replay',stem)
            shutil.move(bundle,dest)
        moved.append((label,dest,rep))
    shutil.rmtree(src);assert not src.exists()
    for label,dest,rep in moved:
        p,loader=run_direct(dest/stem,case/('run-'+label),case/('tmp-'+label),case/('loader-'+label),['seed'],1 if label=='standalone' else 2)
        assert eq(p,ref),(label,receipt(p))
        dbcheck(case/('run-'+label))
        if label=='standalone':
            _,after=strict_inventory(dest,stem);assert after==rep['inventory']
        else:
            assert list(dest.iterdir())==[dest/stem] and sha(dest/stem)==rep['onefile_payload']['launcher_sha256']
        rep.update({'receipt':receipt(p),**loader})
        summary['arms'][label]=rep
        print('DIRECT_RESOURCE_OLD_SMOKE_MOVED',label,receipt(p),loader,flush=True)
    dump('ordinary-delivery',summary)
    return summary

payload_index,=list((root/'target/release/build').glob('ryupy-driver-*/out/runtime_payload.rs'))
decl,=[line for line in payload_index.read_text(encoding='utf-8').splitlines() if line.startswith('("RyuPy.Runtime.dll", include_bytes!(')]
runtime=P(json.loads(decl.removeprefix('("RyuPy.Runtime.dll", include_bytes!(').removesuffix(')),')))
assert runtime.resolve()==(payload_index.parent/'dotnet-artifacts/bin/RyuPy.CPython/release/RyuPy.Runtime.dll').resolve()
runtime_sha=sha(runtime);results={};failures=[]
assert not any((P('/usr/local/share/pyfiglet')/('standard.'+ext)).exists() for ext in ('flf','tlf'))
for ident in WHEELS:
    case=top/ident;case.mkdir();src=case/'src';src.mkdir()
    site,anchor,files,metadata=download_install(ident,src)
    if ident=='pyfiglet':
        entry_src=root/'tests/projects/entries/pyfiglet_sample.py';entry=src/entry_src.name;entry.write_bytes(entry_src.read_bytes());assert entry.read_bytes()==entry_src.read_bytes()
    else:
        entry=src/'tz_resource.py';entry.write_text(TZ_ENTRY,encoding='utf-8')
    stem=entry.stem
    evidence={'wheel':metadata,'entry_sha256':sha(entry),'intent':'unchanged native Pyfiglet application' if ident=='pyfiglet' else 'actual IANA wheel binary data through public importlib.resources, not zoneinfo timezone implementation','refs':{},'jits':{},'builds':{}}
    refs={}
    for ver,cp in cpbins.items():
        cwd=case/('cp-'+ver);cwd.mkdir();e=clean(cwd/'home',cwd/'tmp')
        refs[ver]=invoke([cp,'-SB',entry],cwd,dict(e,PYTHONPATH=str(site)),180)
        evidence['refs'][ver]=receipt(refs[ver])
    print('WHEEL_DUAL_CP',ident,json.dumps(evidence['refs'],ensure_ascii=False),flush=True)
    ref=refs['3.12.13']
    if not eq(*refs.values()) or ref.returncode!=0 or ref.stderr or not ref.stdout:
        failures.append((ident,'CP_REFERENCE'))
    for label,extra in [('default',[]),('explicit_anchor',['--include-module',anchor])]:
        r=invoke([cli,'--native','run',entry,'-I',site,*extra],src)
        evidence['jits'][label]=dict(receipt(r),equals_CP=eq(r,ref))
        print('WHEEL_JIT',ident,label,json.dumps(evidence['jits'][label],ensure_ascii=False),flush=True)
    request=src/'resources.json'
    request.write_text(json.dumps({'schema_version':1,'modules':[{'module':ident,'files':[]},{'module':anchor,'files':files}]}),encoding='utf-8')
    evidence['explicit_request']=json.loads(request.read_text())
    moved=[]
    direct=[cli,'--native',entry,'--mode','standalone']
    arms=[('direct_declared',direct,['--include-module',anchor,'--resources',request])]
    if ident=='pyfiglet':
        arms.extend([('direct_default',direct,[]),('declared',[cli,'--native','build',entry,'--aot'],['--include-module',anchor,'--resources',request])])
    else:
        arms.append(('direct_anchor',direct,['--include-module',anchor]))
    for label,cmdprefix,extra in arms:
        out=src/('out-'+label)
        r=invoke([*cmdprefix,'-o',out,'-I',site,*extra],src,env,1200)
        rep=dict(receipt(r),mode='direct_application' if label.startswith('direct') else 'legacy_explicit_build',moved=False)
        evidence['builds'][label]=rep
        print('WHEEL_AOT_BUILD',ident,label,json.dumps(rep,ensure_ascii=False),flush=True)
        if r.returncode:
            assert not (out/(stem+'.dist')/stem).exists(),'failed build published runtime'
            continue
        dist=out/(stem+'.dist');exe=dist/stem;image_header(exe,'linux-x64')
        m,inventory=strict_inventory(dist,stem)
        rsp,=list((out/(stem+'.build')).rglob('*.ilc.rsp'))
        assert stem.encode()+b'.dll' in rsp.read_bytes()
        actual_runtime,=[P(line.strip()[3:].strip('"')) for line in rsp.read_text(encoding='utf-8-sig').splitlines() if line.strip().startswith('-r:') and P(line.strip()[3:].strip('"')).name=='RyuPy.Runtime.dll']
        assert sha(actual_runtime)==runtime_sha
        rep.update({'manifest_resources':m.get('resources',[]),'module_locations':m.get('module_locations',[]),'scope':m['scope'],'inventory':inventory,'actual_ILC_rsp_sha':sha(rsp),'runtime_sha':runtime_sha})
        dump(ident+'-'+label+'-pre-move',rep)
        print('WHEEL_AOT_RESOURCE_MANIFEST',ident,label,json.dumps({'resources':rep['manifest_resources'],'module_locations':rep['module_locations']},ensure_ascii=False),flush=True)
        for path,data in metadata['selected'].items():
            deployed='internal/resources/v1/modules/'+path
            item=inventory.get(deployed)
            matching=[v for v in m.get('resources',[]) if v.get('relative_path')==deployed]
            if item:
                assert item['sha256']==data['sha256'] and item['size']==data['size']
                # v26 deliberately leaves manifest resource SHA empty after verified snapshot copy;
                # independently measured disk SHA above must equal both real wheel RECORD and installed bytes.
                assert item['role']=='declared_resource'
                assert len(matching)==1 and matching[0]['sha256']=='' and matching[0]['size']==data['size'],matching
                owners=matching[0]['consumer_module_ids']
                owner_locs=[v for v in m.get('module_locations',[]) if v['module_id'] in owners]
                assert len(owner_locs)==1 and owner_locs[0]['module_name']==anchor,owner_locs
            else:
                assert not matching
            if label in ('declared','direct_declared') and not item:
                failures.append((ident,'MISSING_DECLARED_RESOURCE',path))
        if ident=='pyfiglet' and label=='direct_declared':
            rep['rejected_rebuilds']=verify_old_dist_survives(direct,entry,site,anchor,files,request,out,dist,m,inventory,src)
        target=case/('搬迁 '+label)
        shutil.move(dist,target);moved.append((label,target,m,inventory))
    # Verify installation remained untouched by the compiler, then remove entire source/build/wheel/install tree.
    for path,data in metadata['selected'].items():
        assert sha(site/path)==data['sha256'] and (site/path).stat().st_size==data['size']
    assert sha(site/(metadata['distribution']+'/RECORD'))==metadata['installed_record_sha256']
    shutil.rmtree(src);assert not src.exists() and not site.exists() and not entry.exists()
    for label,target,m,inventory in moved:
        before=strict_inventory(target,stem);assert before==(m,inventory)
        r,loader=run_direct(target/stem,case/('run-'+label),case/('tmp-'+label),case/('loader-'+label))
        assert strict_inventory(target,stem)==before
        rep=evidence['builds'][label]
        rep.update({'moved':True,'run':receipt(r),'equals_CP':eq(r,ref),**loader})
        print('WHEEL_MOVED',ident,label,json.dumps({k:rep[k] for k in ('run','equals_CP','moved','actual_ILC_rsp_sha','loader_sha256','manifest_resources','module_locations')},ensure_ascii=False),flush=True)
    if not evidence['jits']['default']['equals_CP']:
        failures.append((ident,'DEFAULT_JIT_NOT_REACHED'))
    if not evidence['builds']['direct_declared'].get('equals_CP'):
        failures.append((ident,'DIRECT_DECLARED_AOT_NOT_REACHED'))
    if ident=='pyfiglet' and not evidence['builds']['declared'].get('equals_CP'):
        failures.append((ident,'LEGACY_DECLARED_AOT_NOT_REACHED'))
    negative='direct_default' if ident=='pyfiglet' else 'direct_anchor'
    control=evidence['builds'][negative]
    expected='ModuleNotFoundError' if ident=='pyfiglet' else 'anchor is not a registered file-backed resource package'
    if not control.get('moved') or control.get('equals_CP') or expected not in control.get('run',{}).get('error',''):
        failures.append((ident,'OLD_DIRECT_NEGATIVE_CHANGED',negative))
    dump(ident,evidence);results[ident]=evidence
smoke=verify_existing_delivery()
dump('overall',{'product':BASE,'tree':TREE,'projects':results,'ordinary_delivery_smoke':smoke,'failures':failures,'notes':'New direct application resource CLI delegates to old ResourcePlan. No inventory inference or default compatibility claim.'})
print('DIRECT_RESOURCE_PHYSICAL_FINISHED',failures,flush=True)
assert not failures,failures
