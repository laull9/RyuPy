"""真实v17旧/显式试点静态注册根；不计时、不去除任何生产资产。"""
import binascii,hashlib,json,os,pathlib,platform,re,shutil,subprocess as sp,sys
P=pathlib.Path;candidate=P.cwd();stock=candidate.parent/'stock'
sys.path.insert(0,str(candidate/'tests'));sys.path.insert(0,str(candidate/'tests/aot'))
from application_layout import application_layout
from manifest_files import check_artifacts
from manifest_options import validate_options
from manifest_verify import no_duplicate_keys,image_header
base='f39732a50760f05753292d6e48ab9718300c33ab';tree='26f25def813f71f4942dd33b6d893d3eb636d9d2'
assert sys.platform=='linux' and platform.machine()=='x86_64'
top=P(os.environ['WORKROOT'])/'sensitivity';top.mkdir();receipts=P(os.environ['RYUPY_PACKAGE_EFFECTS_ROOT'])/'receipts';assert receipts.is_dir()
env={k:v for k,v in os.environ.items() if not k.startswith(('RYUPY_','PYTHONPATH','PYTHONWARNINGS','DOTNET_EventPipe','LD_DEBUG','LD_LIBRARY_PATH'))}
env.update(PYTHONHASHSEED='0',PYTHON_COLORS='0',PYTHONDONTWRITEBYTECODE='1')
def invoke(cmd,cwd,e=env,limit=300):return sp.run(cmd,cwd=cwd,env=e,capture_output=True,timeout=limit)
def good(cmd,cwd,e=env,limit=300):
    r=invoke(cmd,cwd,e,limit);assert r.returncode==0,(cmd,r.stderr[-2000:],r.stdout[-2000:]);return r.stdout
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def H(b):return hashlib.sha256(b).hexdigest()
def receipt(r):return {'exit':r.returncode,'stdout_B':len(r.stdout),'stdout_sha':H(r.stdout),'stderr_B':len(r.stderr),'stderr_sha':H(r.stderr),'error':r.stderr.decode('utf-8','backslashreplace')[-1500:]}
def eq(a,b):return (a.returncode,a.stdout,a.stderr)==(b.returncode,b.stdout,b.stderr)
def dump(name,data):(receipts/(name+'.json')).write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
assert good(['git','rev-parse','HEAD'],stock).strip().decode()==base and good(['git','rev-parse','HEAD^{tree}'],stock).strip().decode()==tree
assert not good(['git','diff','--name-only'],candidate).strip()
assert good(['git','rev-parse','HEAD^'],candidate).strip().decode()=='e1eba9f3eb7d1d6500cb207ab89448459764e390'
assert good(['git','rev-parse','HEAD~3'],candidate).strip().decode()==base
assert good(['dotnet','--version'],candidate).strip()==b'10.0.403'
cpbins={'3.12.13':P(sys.executable).resolve(),'3.9.25':P(os.environ['CP39']).resolve()}
for ver,p in cpbins.items():assert good([p,'-IS','-c','import platform,sys;print(sys.implementation.name,platform.python_version())'],top).strip().decode()=='cpython '+ver
def clean(home,tmp):
    home.mkdir(exist_ok=True);tmp.mkdir(exist_ok=True)
    return {'PATH':'','HOME':str(home),'TMPDIR':str(tmp),'TEMP':str(tmp),'TMP':str(tmp),'LC_ALL':'C.UTF-8','PYTHONUTF8':'1','PYTHONHASHSEED':'0','PYTHON_COLORS':'0','PYTHONHOME':'/absent','PYTHONPATH':'/absent','DOTNET_ROOT':'/absent'}
helper=top/'inspect';helper.mkdir()
for src in ('Inspect.csproj','Program.cs'):shutil.copyfile(candidate/'tests/validation/closed_native_registration'/src,helper/src)
good(['dotnet','build',helper/'Inspect.csproj','-c','Release','-v','minimal'],helper,limit=180)
inspect=helper/'bin/Release/net10.0/Inspect.dll';assert inspect.is_file()
def buildid(p):
    a,=re.findall(rb'Build ID: ([0-9a-f]+)',good(['readelf','-nW',p],top));return a.decode()
def debuglink(exe,debug):
    raw=good(['readelf','-x','.gnu_debuglink',exe],top).decode()
    payload=bytearray()
    for line in raw.splitlines():
        words=line.strip().split()
        if not words or not words[0].startswith('0x'):continue
        for w in words[1:5]:
            if not re.fullmatch(r'[0-9a-fA-F]{8}',w):break
            payload.extend(bytes.fromhex(w))
    end=payload.index(0);assert payload[:end].decode()==debug.name
    crc=(end+1+3)&~3;assert len(payload)==crc+4 and int.from_bytes(payload[crc:crc+4],'little')==binascii.crc32(debug.read_bytes())
groups={'sqlite_runtime':r'PySqlite(?:Connection|Cursor|Statement)?[_.$]','sqlite_pcl':r'SQLitePCL',
        'sqlite_resolver':r'PyApplicationLayout.*(?:ResolveSqlite|InstallSqliteResolver)',
        'math':r'PyMathModule[_.$]','resources':r'PyImportlibResources',
        'closed_init':r'InitializeClosedNativeCore|FinishClosedNativeRegistration|__init_closed_native',
        'sqlite_error':r'PySqliteError','exception_match':r'PyExceptionMatch.*cctor','dbapi_taxonomy':r'PyExceptionHierarchy.*DbApi'}
def symbols(raw):
    lines=raw.decode('utf-8','replace').splitlines()
    return {k:{'count':sum(bool(re.search(p,line,re.I)) for line in lines),'examples':[line[:300] for line in lines if re.search(p,line,re.I)][:5]} for k,p in groups.items()}
def runtime_path(repo):
    payload,=list((repo/'target/release/build').glob('ryupy-driver-*/out/runtime_payload.rs'))
    decl,=[l for l in payload.read_text().splitlines() if l.startswith('("RyuPy.Runtime.dll", include_bytes!(')]
    return P(json.loads(decl.removeprefix('("RyuPy.Runtime.dll", include_bytes!(').removesuffix(')),')))

runtime_shas={arm:sha(runtime_path(repo)) for arm,repo in [('stock',stock),('refactor',candidate)]}
assert runtime_shas['stock']!=runtime_shas['refactor']
print('RUNTIME_ACTUAL_PAYLOAD_SHA',runtime_shas,flush=True)
# New candidate exact embedded runtime literal registry certificate, independent of
# old f31 compiled bytes and using the actual linked input path.
cert=top/'registry-cert';shutil.copytree(candidate/'tests/validation/registrar_helpers/registry_cert',cert)
candidate_runtime=runtime_path(candidate)
good(['dotnet','build',cert/'Registry.csproj','-c','Release','-p:RuntimeDir='+str(candidate_runtime.parent)],cert,limit=180)
certout=cert/'bin/Release/net10.0';assert sha(certout/'RyuPy.Runtime.dll')==runtime_shas['refactor']
raw=good(['dotnet',certout/'Registry.dll',receipts],cert,limit=90)
print(raw.decode(),flush=True)
r=json.loads((receipts/'literal-registry.json').read_text())
assert r['sha']==runtime_shas['refactor'] and r['source_authority_proven'] is False and len(r['literal_names'])==70 and r['sites']==71 and r['forwarded']==1
# Fresh actual full/base registry identity/order compare, and old 11-mode startup ABI.
censuses={}
for arm,repo in [('stock',stock),('refactor',candidate)]:
    runtime=runtime_path(repo);assert sha(runtime)==runtime_shas[arm]
    host=top/('census-'+arm);shutil.copytree(candidate/'tests/validation/registrar_helpers/host',host)
    good(['dotnet','build',host/'Registry.csproj','-c','Release','-p:RuntimeDir='+str(runtime.parent)],host,limit=180)
    hostout=host/'bin/Release/net10.0';assert sha(hostout/'RyuPy.Runtime.dll')==runtime_shas[arm]
    rows={}
    for mode in ('base','full','closed','order-base','order-full'):
        raw=good(['dotnet',hostout/'Registry.dll',mode],host,limit=90)
        row=json.loads(raw)
        assert row['mode']==mode and all(v.startswith('PyModuleNotFoundError:') for v in row['absence'].values())
        assert len(row['registry'])==(3 if mode=='closed' else 68 if mode in ('base','order-base') else 69)
        if mode.startswith('order-'):assert sorted(row['registration_order'])==row['registry'] and len(row['registration_order'])==len(set(row['registration_order']))
        rows[mode]=row;print('ACTUAL_REFACTOR_CENSUS',arm,mode,json.dumps(row,ensure_ascii=False),flush=True)
    payload,=list((repo/'target/release/build').glob('ryupy-driver-*/out/runtime_payload.rs'))
    lexical=(payload.parent/'runtime_registry.rs').read_text()
    rows['lexical_names']=sorted(set(re.findall(r'\("([A-Za-z0-9_.]+)", "[^"]+"\)',lexical)))
    censuses[arm]=rows;dump('census-'+arm,rows)
    startup=top/('startup-'+arm);startup.mkdir()
    for n in ('Program.cs','Startup.csproj'):shutil.copy2(candidate/'tests/runtime_hosts/compiled_startup'/n,startup/n)
    good(['dotnet','build',startup/'Startup.csproj','-c','Release','-p:RuntimeDir='+str(runtime.parent)],startup,limit=180)
    startout=startup/'bin/Release/net10.0';assert sha(startout/'RyuPy.Runtime.dll')==runtime_shas[arm]
    modes=('legacy-initialize','legacy-register','initialize','register','order-initialize','order-register','closed-core','closed-math','closed-after-legacy','closed-after-existing','closed-after-provider')
    receipts_abi={}
    for mode in modes:
        output=good(['dotnet',startout/'Startup.dll',mode],startup,limit=90)
        wanted=b'closed-registration-ok' if mode.startswith('closed-') else b'startup-upgrade-ok'
        assert output.strip()==wanted,(arm,mode,output)
        receipts_abi[mode]=output.decode()
    dump('startup-abi-'+arm,receipts_abi);print('ACTUAL_REFACTOR_STARTUP_ABI',arm,len(receipts_abi),flush=True)
assert censuses['stock']==censuses['refactor'],(censuses['stock'],censuses['refactor'])
print('ACTUAL_REFACTOR_REGISTRY_AND_ORDER_EQUAL',flush=True)

root=P(os.environ['RYUPY_PACKAGE_EFFECTS_ROOT'])/'cases'
all_results={};failures=[]
def sidecars(row):
    return {p:s for p,s in row['inventory'].items() if s['role'] not in ('native_executable','artifact_manifest_self') and not p.endswith('.dbg')}
for name in ('wcwidth','tomli'):
    inputs=root/name;entry_name=(inputs/'entry.txt').read_text().strip()
    files={p.relative_to(inputs).as_posix():p.read_bytes() for p in inputs.rglob('*') if p.is_file() and p.name!='entry.txt'}
    assert entry_name in files
    def write_src(dest):
        dest.mkdir()
        for n,b in files.items():
            path=dest/n;path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(b)
        return dest/entry_name
    case=top/name;case.mkdir();refentry=write_src(case/'cp_src');refs={}
    for ver,cp in cpbins.items():
        cwd=case/('cp-'+ver);cwd.mkdir();run=invoke([cp,'-SB',refentry],cwd,env,300)
        refs[ver]=run
        (receipts/(name+'-cp-'+ver+'.stdout')).write_bytes(run.stdout);(receipts/(name+'-cp-'+ver+'.stderr')).write_bytes(run.stderr)
    dump(name+'-cp',{k:receipt(v) for k,v in refs.items()})
    ref=refs['3.12.13'];assert ref.returncode==0 and ref.stdout and not ref.stderr and eq(*refs.values()),(name,refs)
    print('ORIGINAL_DUAL_CP',name,receipt(ref),flush=True)
    shutil.rmtree(refentry.parent);shutil.rmtree(inputs)
    arms={}
    for arm,repo in [('stock',stock),('refactor',candidate)]:
        try:
            work=case/arm;work.mkdir();entry=write_src(work/'src');src=entry.parent;out=src/'out';stem=entry.stem
            cli=repo/'target/release/ryupy';assert cli.is_file()
            jit=invoke([cli,'--native','run',entry],src,env,300)
            (receipts/(name+'-'+arm+'-jit.stdout')).write_bytes(jit.stdout);(receipts/(name+'-'+arm+'-jit.stderr')).write_bytes(jit.stderr)
            print('ORIGINAL_JIT',name,arm,receipt(jit),flush=True)
            build=invoke([cli,'--native',entry,'--mode','standalone','-o',out],src,env,1200)
            dump(name+'-'+arm+'-build',receipt(build));print('ORIGINAL_BUILD',name,arm,receipt(build),flush=True)
            assert build.returncode==0
            dist=out/(stem+'.dist');exe=dist/stem;outer=out/(stem+'.build')
            layout=application_layout(dist,require_canonical=True);layout.check_public_root(exe)
            manifest=json.loads(layout.manifest.read_text(),object_pairs_hook=no_duplicate_keys);validate_options(manifest['compiler']['options'])
            assert manifest['compiler']['options'].get('closed_native_registration') is None
            assert not manifest['scope']['dynamic_dependency_closure_complete'] and not manifest['scope']['native_retention_proven']
            deployed=check_artifacts(dist,manifest['artifacts'],layout.relative_manifest,allow_omitted=True)
            roles={a['relative_path']:a['role'] for a in manifest['artifacts']};roles[layout.relative_manifest]='artifact_manifest_self'
            inv={k:{'sha256':sha(v),'size':v.stat().st_size,'role':roles[k]} for k,v in deployed.items()}
            assert {p.relative_to(dist).as_posix() for p in dist.rglob('*') if p.is_file()}==set(deployed)
            assert inv['internal/libe_sqlite3.so']['role']=='runtime_native_dependency'
            assert inv['internal/ThirdPartyNotices.sqlite3.txt']['role']=='runtime_dependency_license'
            assert inv['internal/ThirdPartyNotices.sqlite3.txt']['sha256']==sha(stock/'runtime/RyuPy.Runtime/ThirdPartyNotices.sqlite3.txt')
            assert all(not p.endswith(('.py','.pyc','.pyo')) for p in inv)
            rsp,=list(outer.rglob('*.ilc.rsp'));raw=rsp.read_text(encoding='utf-8-sig')
            refdll,=[P(l.strip()[3:].strip('"')) for l in raw.splitlines() if l.strip().startswith('-r:') and P(l.strip()[3:].strip('"')).name=='RyuPy.Runtime.dll']
            assert sha(refdll)==runtime_shas[arm]
            managed,=[p for p in outer.rglob(stem+'.dll') if p.parent.name.startswith('attempt-')]
            pe=json.loads(good(['dotnet',inspect,managed],top))
            assert pe['protectedInit'] and pe['init']=='InitializeCompiledBase' and not pe['directCalls'],pe
            objopt,=[l.strip().split(':',1)[1].strip('"') for l in raw.splitlines() if l.strip().startswith(('-o:','--out:'))]
            host,=list(outer.rglob('Host.csproj'));obj=P(objopt);obj=(obj if obj.is_absolute() else host.parent/obj).resolve()
            assert obj.is_file() and obj.is_relative_to(outer)
            debug,=[p for p in deployed.values() if p.suffix=='.dbg']
            b_id=buildid(exe);assert b_id==buildid(debug);debuglink(exe,debug)
            obj_nm=good(['nm','--defined-only','--format=posix',obj],top,limit=120)
            obj_syms=symbols(obj_nm)
            elfnm=good(['nm','--defined-only','--format=posix',debug],top,limit=120)
            linked=symbols(elfnm);reloc=symbols(good(['objdump','-rw',obj],top,limit=120))
            info={'registrar_helper_refactor':arm=='refactor','runtime_payload_sha':sha(refdll),'managed_pe':pe,'object_sha':sha(obj),'build_id':b_id,'inventory':inv,'scope':manifest['scope'],'object_symbols':obj_syms,'linked_symbols':linked,'relocations':reloc,'jit':receipt(jit),'jit_matches':eq(ref,jit),'executable_B':exe.stat().st_size,'debug_B':debug.stat().st_size,'dist_B':sum(x['size'] for x in inv.values())}
            dump(name+'-'+arm+'-link',info)
            print('ORIGINAL_LINK',name,arm,info['executable_B'],info['debug_B'],info['dist_B'],{k:v['count'] for k,v in linked.items()},flush=True)
            moved=work/'搬迁 & app';shutil.copytree(dist,moved);shutil.rmtree(src);assert not src.exists()
            moved_layout=application_layout(moved,require_canonical=True);moved_layout.check_public_root(moved/stem)
            mfiles=check_artifacts(moved,manifest['artifacts'],moved_layout.relative_manifest,allow_omitted=True)
            assert {k:sha(v) for k,v in mfiles.items()}=={k:v['sha256'] for k,v in inv.items()}
            moved_runs=[]
            for repeat in (1,2):
                cwd=work/('run-'+str(repeat));cwd.mkdir();tmp=work/('tmp-'+str(repeat));audit=work/('loader-'+str(repeat));audit.mkdir()
                runenv=clean(cwd/'home',tmp);runenv.update(LD_DEBUG='libs',LD_DEBUG_OUTPUT=str(audit/'ld'))
                actual=invoke([moved/stem],cwd,runenv,300);log,=list(audit.glob('ld.*'));trace=log.read_bytes()
                (receipts/(name+'-'+arm+'-ldr-'+str(repeat)+'.txt')).write_bytes(trace)
                (receipts/(name+'-'+arm+'-actual-'+str(repeat)+'.stdout')).write_bytes(actual.stdout)
                (receipts/(name+'-'+arm+'-actual-'+str(repeat)+'.stderr')).write_bytes(actual.stderr)
                moved_runs.append({'actual':receipt(actual),'matches_dual_cp':eq(ref,actual),'loader_sha':sha(log),'loader_B':len(trace),'no_cpython_coreclr':bool(trace) and not re.search(rb'libpython|RyuPy[.]CPython|libcoreclr|libhostfxr',trace,re.I),'empty_tmp':not list(tmp.iterdir())})
                dump(name+'-'+arm+'-moved',moved_runs)
                print('ORIGINAL_MOVED',name,arm,repeat,moved_runs[-1],flush=True)
            info['moved']=moved_runs;arms[arm]=info
            dump(name+'-'+arm+'-finished',info)
        except Exception as error:
            failures.append({'project':name,'arm':arm,'error':str(error)[:2000]})
            dump('failures',failures);print('SENSITIVITY_FAILURE',failures[-1],flush=True)
    if set(arms)=={'stock','refactor'}:
        old,new=arms['stock'],arms['refactor']
        assets=sidecars(old)==sidecars(new)
        correctness=all(a['jit_matches'] and all(x['matches_dual_cp'] and x['no_cpython_coreclr'] and x['empty_tmp'] for x in a['moved']) for a in arms.values())
        reduction={k:1-new[k]/old[k] for k in ('executable_B','debug_B','dist_B')}
        preserved_roots=all(a['linked_symbols'][k]['count']>0 for a in arms.values() for k in ('sqlite_runtime','sqlite_pcl','sqlite_resolver','math','resources'))
        all_results[name]={'assets_identical':assets,'actual_paths_correct':correctness,'size_reduction':reduction,'preserved_roots':preserved_roots,'stock':{k:old[k] for k in ('executable_B','debug_B','dist_B')},'refactor':{k:new[k] for k in ('executable_B','debug_B','dist_B')}}
        dump('summary',all_results);print('ACTUAL_REFACTOR_RESULT',name,all_results[name],flush=True)
        if not assets or not correctness or not preserved_roots:failures.append({'project':name,'error':'actual output, loader, temp or sidecar mismatch'})
dump('overall',{'product_base':base,'exact_product':'e1eba9f3eb7d1d6500cb207ab89448459764e390','admission_proven':False,'scope':False,'refactor':True,'results':all_results,'all_registry_roots_retained':len(all_results)==2 and all(x['preserved_roots'] for x in all_results.values()),'failures':failures})
assert len(all_results)==2 and not failures,failures

# Exact old already-accepted Core/Math physical compiler path: no new
# grouped initializer or registrar methodrefs may appear.
old_flag='--experimental-closed-native-registration'
old_sources={'sieve':candidate/'tests/benchmarks/sieve.py','math_control':candidate/'tests/validation/closed_native_registration/math_control.py'}
for name,old_source in old_sources.items():
    work=top/('old-strict-'+name);work.mkdir();src=work/'src';src.mkdir();entry=src/old_source.name;entry.write_bytes(old_source.read_bytes());out=src/'out';stem=entry.stem
    refs={v:invoke([cp,'-SB',entry],work,env,300) for v,cp in cpbins.items()}
    ref=refs['3.12.13'];assert ref.returncode==0 and ref.stdout and not ref.stderr and eq(*refs.values())
    actual=invoke([candidate/'target/release/ryupy',old_flag,'--native',entry,'--mode','standalone','-o',out],src,env,1200)
    assert actual.returncode==0,receipt(actual)
    dist=out/(stem+'.dist');outer=out/(stem+'.build');exe=dist/stem
    layout=application_layout(dist,require_canonical=True);layout.check_public_root(exe)
    manifest=json.loads(layout.manifest.read_text(),object_pairs_hook=no_duplicate_keys);validate_options(manifest['compiler']['options'])
    plan=manifest['compiler']['options']['closed_native_registration']
    expected=['core','math'] if name=='math_control' else ['core']
    assert plan=={'schema_version':1,'entry_module':0,'source_domain':'single-hard-numeric-v1','registrars':expected,'runtime_dependency_closure_proven':False}
    assert not manifest['scope']['native_retention_proven'] and not manifest['scope']['dynamic_dependency_closure_complete']
    files=check_artifacts(dist,manifest['artifacts'],layout.relative_manifest,allow_omitted=True)
    inv={k:sha(v) for k,v in files.items()}
    assert {p.relative_to(dist).as_posix() for p in dist.rglob('*') if p.is_file()}==set(files)
    assert inv['internal/ThirdPartyNotices.sqlite3.txt']==sha(stock/'runtime/RyuPy.Runtime/ThirdPartyNotices.sqlite3.txt') and 'internal/libe_sqlite3.so' in inv
    rsp,=list(outer.rglob('*.ilc.rsp'));refdll,=[P(l.strip()[3:].strip('"')) for l in rsp.read_text(encoding='utf-8-sig').splitlines() if l.strip().startswith('-r:') and P(l.strip()[3:].strip('"')).name=='RyuPy.Runtime.dll']
    assert sha(refdll)==runtime_shas['refactor']
    managed,=[p for p in outer.rglob(stem+'.dll') if p.parent.name.startswith('attempt-')]
    pe=json.loads(good(['dotnet',inspect,managed],top))
    expected_calls=['InitializeClosedNativeCore']+(['RegisterClosedNativeMath'] if name=='math_control' else [])+['FinishClosedNativeRegistration']
    assert pe['protectedInit'] and pe['init']=='__init_closed_native' and pe['directCalls']==expected_calls
    debug,=[p for p in files.values() if p.suffix=='.dbg']
    assert buildid(exe)==buildid(debug);debuglink(exe,debug)
    linked=symbols(good(['nm','--defined-only','--format=posix',debug],top,limit=120))
    assert linked['sqlite_runtime']['count']==linked['sqlite_pcl']['count']==linked['sqlite_resolver']['count']==0
    moved=work/'moved & source-free';shutil.copytree(dist,moved);shutil.rmtree(src);assert not src.exists()
    moved_layout=application_layout(moved,require_canonical=True);moved_layout.check_public_root(moved/stem)
    assert {k:sha(v) for k,v in check_artifacts(moved,manifest['artifacts'],moved_layout.relative_manifest,allow_omitted=True).items()}==inv
    cwd=work/'run';cwd.mkdir();tmp=work/'tmp';audit=work/'loader';audit.mkdir()
    runenv=clean(cwd/'home',tmp);runenv.update(LD_DEBUG='libs',LD_DEBUG_OUTPUT=str(audit/'ld'))
    run=invoke([moved/stem],cwd,runenv,300);trace,=audit.glob('ld.*')
    assert eq(ref,run) and trace.stat().st_size>0 and not re.search(rb'libpython|RyuPy[.]CPython|libcoreclr|libhostfxr',trace.read_bytes(),re.I) and not list(tmp.iterdir())
    row={'ref':receipt(ref),'actual':receipt(run),'managed_pe':pe,'linked_symbols':linked,'inventory':inv,'actual_runtime_sha':sha(candidate_runtime)}
    dump('old-strict-'+name,row);print('ACTUAL_OLD_STRICT_PHYSICAL',name,row['actual'],pe,flush=True)
