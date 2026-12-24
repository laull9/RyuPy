"""精确v16原生静态图资格观察；只读真实编译库存，不删资产，不承诺strict single。"""
import base64,binascii,hashlib,json,os,pathlib,platform,re,shutil,sqlite3,subprocess as sp,sys,xml.etree.ElementTree as ET,zipfile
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
top=P(os.environ['WORKROOT'])/'admit';top.mkdir();receipts=top.parent/'receipts';receipts.mkdir();cli=root/'target/release/ryupy'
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


# 候选与负控不是通用准入白名单：所有观测到的未知运行时边仍阻挡严格单体。
selected=('sortedcontainers','tomli','dynamic-file-reflection','pyfiglet','sqlite-portable')
groups={'native_registration':r'PyNativeModules.*Register','system_init':r'PySystem.*Initialize',
        'sqlite_runtime':r'PySqlite(?:Connection|Cursor|Statement)?[_.$]','sqlite_pcl':r'SQLitePCL',
        'sqlite_resolver':r'PyApplicationLayout.*(?:ResolveSqlite|InstallSqliteResolver)',
        'resource_runtime':r'PyImportlibResources','dynamic_import':r'PyImportlib.*(?:ImportModule|CreateAttributes)|PyModuleImport',
        'reflect_runtime':r'PyInspect','file_runtime':r'PyIO.*Open'}
def symbol_groups(raw,limit=15):
    lines=raw.decode('utf-8','replace').splitlines()
    return {k:{'count':sum(bool(re.search(p,line,re.I)) for line in lines),
               'examples':[line[:500] for line in lines if re.search(p,line,re.I)][:limit]}
            for k,p in groups.items()}
def buildid(p):
    m=re.findall(rb'Build ID: ([0-9a-f]+)',good(['readelf','-nW',p],top));assert len(m)==1,(p,m)
    return m[0].decode()
def verify_debuglink(exe,debug):
    raw=good(['readelf','-x','.gnu_debuglink',exe],top).decode('utf-8','replace')
    payload=bytearray()
    for line in raw.splitlines():
        words=line.strip().split()
        if not words or not words[0].startswith('0x'):continue
        for word in words[1:5]:
            if not re.fullmatch(r'[0-9a-fA-F]{8}',word):break
            payload.extend(bytes.fromhex(word))
    end=payload.index(0);assert bytes(payload[:end]).decode()==debug.name
    crc=(end+1+3)&~3;assert len(payload)==crc+4
    assert int.from_bytes(payload[crc:crc+4],'little')==binascii.crc32(debug.read_bytes())
def packages(assetfile):
    a=json.loads(assetfile.read_text(encoding='utf-8-sig'));folders=list(map(P,a['packageFolders']))
    accepted={}
    for name,lib in a['libraries'].items():
        if not (name.lower().startswith('sqlitepclraw.') or name.lower().startswith('microsoft.data.sqlite')):continue
        assert lib['type']=='package'
        path,=[root/lib['path'] for root in folders if (root/lib['path']).is_dir()]
        package,=path.glob('*.nupkg')
        # SDK本次 restore 中对应的锁定公共包，非任意第三方下载或系统库。
        actual=base64.b64encode(hashlib.sha512(package.read_bytes()).digest()).decode()
        assert actual==lib['sha512'],(name,'SDK locked package SHA512 mismatch')
        with zipfile.ZipFile(package) as z:
            members=z.namelist();nuspec,=[i for i in members if i.endswith('.nuspec') and '/' not in i]
            xml=ET.fromstring(z.read(nuspec))
            metadata=next(e for e in xml if e.tag.rsplit('}',1)[-1]=='metadata')
            fields={e.tag.rsplit('}',1)[-1]:dict(e.attrib) if e.attrib else e.text for e in metadata
                    if e.tag.rsplit('}',1)[-1] in ('id','version','repository','license','licenseUrl','projectUrl')}
            entries=[i for i in members if re.search(r'(?:[.]a|[.]lib|[.]so(?:[.]\d+)*|[.]dylib|[.]dll)$',i,re.I)]
        target_native={}
        for target,items in a['targets'].items():
            if name not in items:continue
            info=items[name]
            picked=[p for p in info.get('native',{})]
            rid={p:v for p,v in info.get('runtimeTargets',{}).items() if v.get('assetType')=='native'}
            if picked or rid:target_native[target]={'native':picked,'runtimeTargets':rid}
        accepted[name]={'sha512':actual,'nuspec_metadata':fields,'binary_members':entries,'target_native_inputs':target_native,
                        'archive_members':[i for i in entries if i.lower().endswith(('.a','.lib'))]}
    assert 'Microsoft.Data.Sqlite/10.0.15' in accepted
    assert 'SQLitePCLRaw.bundle_e_sqlite3/2.1.13' in accepted
    return accepted
def run_native(exe,args,cwd,tmp,audit):
    cwd.mkdir();audit.mkdir();e=clean(cwd/'home',tmp)
    e.update(PYTHONHOME='/absent',PYTHONPATH='/absent',DOTNET_ROOT='/absent',LD_DEBUG='libs',LD_DEBUG_OUTPUT=str(audit/'ld'))
    r=invoke([exe,*args],cwd,e,300)
    ld=list(audit.glob('ld.*'));assert len(ld)==1
    raw=ld[0].read_bytes()
    assert raw and not re.search(rb'libpython|RyuPy[.]CPython|libcoreclr|libhostfxr',raw,re.I)
    assert not list(tmp.iterdir())
    return r,raw
results={}
for ident in selected:
    case=top/ident;case.mkdir();src=case/'src';src.mkdir();args=[];roots=[]
    if ident=='sqlite-portable':
        entry_src=root/'tests/aot/sqlite3/portable.py';incs=[];archive_sha=None;args=['seed']
    elif ident=='dynamic-file-reflection':
        incs=[];archive_sha=None
        (src/'reflect_probe.py').write_bytes((root/'tests/e2e/phase3/native_inspect_dynamic_startup.py').read_bytes())
        entry_src=src/'mixed.py'
        entry_src.write_text("import reflect_probe\nimport sys\nwith open(sys.argv[1], 'r', encoding='utf-8') as f:\n    print(f.read())\n",encoding='utf-8')
        supplied=case/'independent-argument-input.txt';supplied.write_text("真实参数文件",encoding='utf-8');args=[str(supplied)]
    else:
        row,=[r for r in rows if r['id']==ident];entry_src=root/'tests/projects'/row['entry'];incs,archive_sha=locked_sdist(row,src);roots=[row['import']]
    entry=src/entry_src.name
    if entry!=entry_src:entry.write_bytes(entry_src.read_bytes())
    stem=entry.stem
    refs={}
    for ver,cp in cpbins.items():
        cwd=case/('cp-'+ver);cwd.mkdir();e=clean(cwd/'home',cwd/'tmp')
        refs[ver]=invoke([cp,'-SB',entry,*args],cwd,dict(e,PYTHONPATH=os.pathsep.join(map(str,incs))),180)
        if ident=='sqlite-portable':dbcheck(cwd)
    assert eq(*refs.values()) and all(r.returncode==0 and r.stdout and not r.stderr for r in refs.values()),(ident,{k:receipt(v) for k,v in refs.items()})
    ref=refs['3.12.13'];print('ADMIT_DUAL_CP',ident,receipt(ref),flush=True)
    out=src/'out';r=invoke([cli,'--native',entry,'--mode','standalone','-o',out,*[x for p in incs for x in ('-I',p)]],src,env,1200)
    print('ADMIT_REAL_BUILD',ident,receipt(r),flush=True);assert r.returncode==0
    dist=out/(stem+'.dist');exe=dist/stem
    layout=application_layout(dist,require_canonical=True);layout.check_public_root(exe)
    owned=product(dist,stem,roots);manifest=json.loads(layout.manifest.read_text(),object_pairs_hook=no_duplicate_keys)
    files=check_artifacts(dist,manifest['artifacts'],layout.relative_manifest,allow_omitted=True)
    assert {p.relative_to(dist).as_posix() for p in dist.rglob('*') if p.is_file()}==set(files)
    roles={a['relative_path']:a['role'] for a in manifest['artifacts']};roles[layout.relative_manifest]='artifact_manifest_self'
    inventory={p:{'size':f.stat().st_size,'sha256':sha(f),'role':roles[p]} for p,f in files.items()}
    assert 'internal/libe_sqlite3.so' in inventory and inventory['internal/libe_sqlite3.so']['role']=='runtime_native_dependency'
    license='internal/ThirdPartyNotices.sqlite3.txt';assert inventory[license]['role']=='runtime_dependency_license' and inventory[license]['sha256']==sha(root/'runtime/RyuPy.Runtime/ThirdPartyNotices.sqlite3.txt')
    assert not any(p.name.startswith('libpython') or p.name=='cpython-provider.json' or p.suffix in ('.py','.pyc') for p in files.values())
    assert manifest['scope']['dynamic_dependency_closure_complete'] is False and manifest['scope']['native_retention_proven'] is False
    rsp,=list((out/(stem+'.build')).rglob('*.ilc.rsp'));raw=rsp.read_text(encoding='utf-8-sig')
    assert stem.encode()+b'.dll' in raw.encode()
    rr=[P(line.strip()[3:].strip('"')) for line in raw.splitlines() if line.strip().startswith('-r:') and P(line.strip()[3:].strip('"')).name=='RyuPy.Runtime.dll']
    actual_runtime,=rr;assert sha(actual_runtime)==runtime_sha
    input_refs=[P(line.strip()[3:].strip('"')).name for line in raw.splitlines() if line.strip().startswith('-r:')]
    assert len(input_refs)>100 and any('SQLitePCLRaw' in name for name in input_refs)
    # SDK生成的真正 ILC response 指向本次 obj，非随意挑 SDK 预编译 .o。
    object_options=[line.strip().split(':',1)[1].strip('"') for line in raw.splitlines() if line.strip().startswith(('-o:','--out:'))]
    if len(object_options)!=1:raise AssertionError(('ILC object output not uniquely proven',object_options,[line for line in raw.splitlines() if '.o' in line][:8]))
    actual_obj=P(object_options[0])
    host_project,=list((out/(stem+'.build')).rglob('Host.csproj'))
    actual_obj=(actual_obj if actual_obj.is_absolute() else host_project.parent/actual_obj).resolve()
    assert actual_obj.is_file() and actual_obj.suffix=='.o' and actual_obj.is_relative_to(out/(stem+'.build'))
    # 链接对象和最终 ELF 配对符号分别核，不用 .NET 引用数作可达性或动态闭包证明。
    debug_candidates=[f for p,f in files.items() if f.suffix=='.dbg']
    debug,=debug_candidates;assert buildid(exe)==buildid(debug);verify_debuglink(exe,debug)
    objsha=sha(actual_obj)
    objsyms=symbol_groups(good(['nm','--defined-only','--format=posix',actual_obj],top,limit=120))
    finalsyms=symbol_groups(good(['nm','--defined-only','--format=posix',debug],top,limit=120))
    relocs=symbol_groups(good(['objdump','-rw',actual_obj],top,limit=120))
    package_asset,=list((out/(stem+'.build')).rglob('project.assets.json'))
    pkg=packages(package_asset)
    print('ADMIT_ACTUAL_LINK',ident,json.dumps({'obj_sha':sha(actual_obj),'obj_B':actual_obj.stat().st_size,
        'build_id':buildid(exe),'ilc_ref_count':len(input_refs),'ilc_sqlite_refs':[x for x in input_refs if 'sqlite' in x.lower()],
        'object_counts':{k:v['count'] for k,v in objsyms.items()},'linked_counts':{k:v['count'] for k,v in finalsyms.items()},'reloc_counts':{k:v['count'] for k,v in relocs.items()},
        'native_needed':elf_needed(exe),'sqlite_packages':{k:{'archive_members':v['archive_members'],'repo':v['nuspec_metadata'].get('repository'),'target_native_inputs':v['target_native_inputs']} for k,v in pkg.items()}},ensure_ascii=False),flush=True)
    module_names=[m['module_name'] for m in manifest['sources']]
    blocking=['external runtime_native_dependency (actual SDK SQLite dynamic lib)','runtime_dynamic_closure_complete=false','native_retention_proven=false','no audited embedded license delivery']
    if ident=='pyfiglet':
        resource='internal/resources/v1/modules/pyfiglet/fonts/standard.flf';assert resource in inventory
        source_font,=[p for inc in incs for p in P(inc).rglob('standard.flf') if p.parent.name=='fonts']
        assert inventory[resource]['sha256']==sha(source_font)
        blocking.append('declared traversable resource requires real path')
    elif ident=='dynamic-file-reflection':
        assert 'reflect_probe' in module_names
        blocking+=['computed import + saved callable aliases + reflection not a closed static all-path proof','argument-origin file path is external input, not automatically a bundled asset; unknown provenance blocks strict profile']
    elif ident=='sqlite-portable':blocking.append('actual SQLite DB use and native initialization')
    else:
        assert not manifest['scope']['resources_included'] and not any('sqlite' in m.lower() for m in module_names)
    # 真正观察到 runtime SQLite 代码被物化在两个独立不导入 SQLite 的应用最终配对符号中。
    # 若 SDK 不再保命名符号，独立当轮证据不足，停止而非将缺符号解释为可删。
    for k in ('sqlite_runtime','sqlite_pcl','sqlite_resolver'):
        assert objsyms[k]['count']>0 and finalsyms[k]['count']>0,(ident,k,'retained symbol evidence absent')
    moved=case/'搬迁 native';shutil.copytree(dist,moved);shutil.rmtree(src)
    assert not src.exists()
    moved_layout=application_layout(moved,require_canonical=True);moved_layout.check_public_root(moved/stem)
    moved_files=check_artifacts(moved,manifest['artifacts'],moved_layout.relative_manifest,allow_omitted=True)
    assert {k:sha(p) for k,p in moved_files.items()}=={k:v['sha256'] for k,v in inventory.items()}
    cwd=case/'run';actual,loader=run_native(moved/stem,args,cwd,case/'tmp',case/'loader')
    assert eq(actual,ref),(ident,receipt(actual))
    if ident=='sqlite-portable':
        dbcheck(cwd)
        assert any(b'calling init:' in line and str(moved/'internal/libe_sqlite3.so').encode() in line for line in loader.splitlines())
    result={'source_modules':module_names,'source_archive_sha':archive_sha,'actual_ilc_rsp_sha':H(raw.encode()),'actual_ilc_runtime_sha':runtime_sha,'object_sha':objsha,
            'object_symbol_groups':objsyms,'linked_debug_symbol_groups':finalsyms,'object_relocation_groups':relocs,'binary_build_id':buildid(moved/stem),
            'real_elf_needed':elf_needed(moved/stem),'actual_sdk_packages':pkg,'manifest_scope':manifest['scope'],'inventory':inventory,
            'ref_output':receipt(ref),'moved_output':receipt(actual),'no_cpython_coreclr_loader':True,'no_product_assets_deleted':True,
            'strict_single_admission':'refused','blockers':blocking}
    dump(ident,result);results[ident]=result
    print('ADMIT_REFUSAL',ident,json.dumps({'blockers':blocking,'actual_output':receipt(actual),'symbol_counts':{k:v['count'] for k,v in finalsyms.items()}},ensure_ascii=False),flush=True)
dump('overall',{'product':BASE,'tree':TREE,'projects':results,'strict_single_admitted':0,'not_a_complete_static_or_dynamic_dependency_proof':True})
