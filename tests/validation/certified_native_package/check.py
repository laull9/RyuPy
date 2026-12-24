"""Actual original default/explicit direct NativeAOT, locked reference and authority controls."""
import binascii,hashlib,json,os,pathlib,re,shutil,subprocess as sp,sys
P=pathlib.Path;repo=P.cwd()
sys.path.insert(0,str(repo/'tests/aot'));sys.path.insert(0,str(repo/'tests'))
from application_layout import application_layout
from manifest_files import check_artifacts
from manifest_options import validate_options
from manifest_verify import no_duplicate_keys
root=P(os.environ['RYUPY_PACKAGE_EFFECTS_ROOT']);receipts=root/'receipts';cli=repo/'target/release/ryupy'
refenv={k:v for k,v in os.environ.items() if not k.startswith(('RYUPY_','PYTHONPATH','PYTHONWARNINGS','LD_DEBUG','LD_LIBRARY_PATH','DOTNET_EventPipe'))}
refenv.update(PYTHONHASHSEED='0',PYTHON_COLORS='0',PYTHONDONTWRITEBYTECODE='1',PYTHONUTF8='1')
def run(cmd,cwd,env=refenv,limit=1200):
    return sp.run(cmd,cwd=cwd,env=env,capture_output=True,timeout=limit)
def good(cmd,cwd,env=refenv,limit=1200):
    r=run(cmd,cwd,env,limit);assert r.returncode==0,(str(cmd),r.stderr[-3000:],r.stdout[-1000:]);return r.stdout
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def eq(a,b):return (a.returncode,a.stdout,a.stderr)==(b.returncode,b.stdout,b.stderr)
def receipt(r):return {'exit':r.returncode,'stdout_B':len(r.stdout),'stdout_sha':hashlib.sha256(r.stdout).hexdigest(),'stderr_B':len(r.stderr),'stderr':r.stderr.decode('utf-8','backslashreplace')[-1500:]}
def dump(name,obj):(receipts/(name+'.json')).write_text(json.dumps(obj,ensure_ascii=False,indent=2))
cert_path=P(os.environ['ACTUAL_CERT_PATH']);assert cert_path.is_file()
cert=json.loads(cert_path.read_text());assert cert and cert['effect_contract']=='closed-native-package-plain-v1'
payload=cert_path.with_name('runtime_payload.rs')
decl,=[l for l in payload.read_text().splitlines() if l.startswith('("RyuPy.Runtime.dll", include_bytes!(')]
embedded=P(json.loads(decl.removeprefix('("RyuPy.Runtime.dll", include_bytes!(').removesuffix(')),')))
assert sha(embedded)==cert['runtime_sha256'];dump('actual-build-certificate',cert)
print('ACTUAL_PRODUCT_EMBEDDED_CERTIFICATE',cert['runtime_sha256'],cert['audit_source_sha256'],cert['sites'],flush=True)
case=root/'cases';src0=case/'wcwidth';entry_name=(src0/'entry.txt').read_text().strip()
files={p.relative_to(src0).as_posix():p.read_bytes() for p in src0.rglob('*') if p.is_file() and p.name!='entry.txt'}
assert entry_name in files
def write_src(path):
    path.mkdir()
    for n,b in files.items():p=path/n;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(b)
    return path/entry_name
top=root/'physical';top.mkdir();refsrc=write_src(top/'cp-src')
refs={}
for v,cp in [('3.12.13',sys.executable),('3.9.25',os.environ['CP39'])]:
    assert good([cp,'-IS','-c','import platform,sys;print(sys.implementation.name,platform.python_version())'],top).strip().decode()=='cpython '+v
    refs[v]=run([cp,'-SB',refsrc],top,refenv,180)
    (receipts/('cp-'+v+'.stdout')).write_bytes(refs[v].stdout);(receipts/('cp-'+v+'.stderr')).write_bytes(refs[v].stderr)
ref=refs['3.12.13'];assert eq(*refs.values()) and ref.returncode==0 and ref.stdout and not ref.stderr
print('ACTUAL_ORIGINAL_DUAL_CP',receipt(ref),flush=True)
shutil.rmtree(refsrc.parent);shutil.rmtree(src0);shutil.rmtree(root/'locked'/'wcwidth')
inspect=top/'inspect';inspect.mkdir()
for n in ('Inspect.csproj','Program.cs'):shutil.copy2(repo/'tests/validation/certified_native_package'/n,inspect/n)
good(['dotnet','build',inspect/'Inspect.csproj','-c','Release'],inspect,limit=180)
inspect=inspect/'bin/Release/net10.0/Inspect.dll'
results={}
for arm in ('package','default'):
    work=top/arm;work.mkdir();entry=write_src(work/'src');src=entry.parent;out=src/'out';stem=entry.stem
    jit=run([cli,'--native','run',entry],src,refenv,180);assert eq(ref,jit),receipt(jit)
    cmd=[cli,'--native',entry,'--mode','standalone','-o',out]
    if arm=='package':cmd.insert(1,'--experimental-closed-native-package-registration')
    built=run(cmd,src,refenv)
    dump(arm+'-build',receipt(built));print('ACTUAL_PRODUCT_BUILD',arm,receipt(built),flush=True)
    assert built.returncode==0
    dist=out/(stem+'.dist');outer=out/(stem+'.build');exe=dist/stem
    layout=application_layout(dist,require_canonical=True);layout.check_public_root(exe)
    m=json.loads(layout.manifest.read_text(),object_pairs_hook=no_duplicate_keys);validate_options(m['compiler']['options'])
    plan=m['compiler']['options'].get('closed_native_package_registration');assert not m['scope']['dynamic_dependency_closure_complete'] and not m['scope']['native_retention_proven']
    if arm=='package':
        assert plan['registrar_mask']==3233 and plan['literal_absent_roots']==['backports'] and len(plan['source_graph'])==7
        assert plan['runtime_sha256']==cert['runtime_sha256'] and plan['audit_source_sha256']==cert['audit_source_sha256']
        for row in plan['source_graph']:
            logical=row['logical_source'];relative=logical.split('/',1)[1]
            assert row['source_sha256']==hashlib.sha256(files[relative]).hexdigest()
    else: assert plan is None
    deployed=check_artifacts(dist,m['artifacts'],layout.relative_manifest,allow_omitted=True)
    roles={a['relative_path']:a['role'] for a in m['artifacts']};roles[layout.relative_manifest]='artifact_manifest_self'
    inv={k:{'size':v.stat().st_size,'sha256':sha(v),'role':roles[k]} for k,v in deployed.items()}
    assert {p.relative_to(dist).as_posix() for p in dist.rglob('*') if p.is_file()}==set(inv)
    assert 'internal/libe_sqlite3.so' in inv and inv['internal/ThirdPartyNotices.sqlite3.txt']['sha256']==sha(repo/'runtime/RyuPy.Runtime/ThirdPartyNotices.sqlite3.txt')
    assert all(not p.endswith(('.py','.pyc','.pyo')) for p in inv)
    managed,=[p for p in outer.rglob(stem+'.dll') if p.parent.name.startswith('attempt-')]
    pe=json.loads(good(['dotnet',inspect,managed],top))
    if arm=='package':
        assert sha(managed)==plan['managed_sha256'] and pe['init']=='__init_closed_native' and pe['groupedMask']==3233 and pe['protectedInit']
        assert pe['directCalls']==['InitializeClosedNativeCorePlan','RegisterClosedNativePlanFunctools','RegisterClosedNativePlanFuture','RegisterClosedNativePlanWarnings','RegisterClosedNativePlanOs','FinishClosedNativeRegistrationPlan'],pe
    else:assert pe['init']=='InitializeCompiledBase' and not pe['directCalls'] and pe['groupedMask'] is None
    rsp,=list(outer.rglob('*.ilc.rsp'));raw=rsp.read_text(encoding='utf-8-sig')
    runtime_ref,=[P(l.strip()[3:].strip('"')) for l in raw.splitlines() if l.strip().startswith('-r:') and P(l.strip()[3:].strip('"')).name=='RyuPy.Runtime.dll']
    assert sha(runtime_ref)==cert['runtime_sha256']
    debug,=[p for p in deployed.values() if p.suffix=='.dbg']
    def build_id(p):
        v,=re.findall(rb'Build ID: ([0-9a-f]+)',good(['readelf','-nW',p],top));return v.decode()
    assert build_id(exe)==build_id(debug)
    dl=good(['readelf','-x','.gnu_debuglink',exe],top).decode()
    data=bytearray()
    for line in dl.splitlines():
        words=line.strip().split()
        if not words or not words[0].startswith('0x'):continue
        for word in words[1:5]:
            if not re.fullmatch(r'[0-9a-fA-F]{8}',word):break
            data.extend(bytes.fromhex(word))
    end=data.index(0);assert data[:end].decode()==debug.name
    crc=(end+1+3)&~3;assert len(data)==crc+4 and int.from_bytes(data[crc:crc+4],'little')==binascii.crc32(debug.read_bytes())
    objopt,=[l.strip().split(':',1)[1].strip('"') for l in raw.splitlines() if l.strip().startswith(('-o:','--out:'))]
    host,=list(outer.rglob('Host.csproj'));obj=P(objopt);obj=(obj if obj.is_absolute() else host.parent/obj).resolve()
    assert obj.is_file() and obj.is_relative_to(outer)
    patterns={'sqlite_runtime':r'^.*PySqlite(?:Connection|Cursor|Statement)?[_.$].*$','sqlite_pcl':r'^.*SQLitePCL.*$','sqlite_resolver':r'^.*PyApplicationLayout.*(?:ResolveSqlite|InstallSqliteResolver).*$','warnings':r'^.*PyWarnings.*$','functools':r'^.*PyFunctools.*$'}
    count=lambda text:{k:len(re.findall(p,text,re.M)) for k,p in patterns.items()}
    roots=count(good(['nm','--defined-only','--format=posix',debug],top,limit=120).decode())
    objroots=count(good(['nm','--defined-only','--format=posix',obj],top,limit=120).decode())
    reloc=count(good(['objdump','-rw',obj],top,limit=120).decode())
    if arm=='package':
        assert all(x[k]==0 for x in (roots,objroots,reloc) for k in ('sqlite_runtime','sqlite_pcl','sqlite_resolver')),(roots,objroots,reloc)
    else:
        assert all(x[k]>0 for x in (roots,objroots) for k in ('sqlite_runtime','sqlite_pcl','sqlite_resolver'))
    print('ACTUAL_PRODUCT_OBJECT_LINK_ROOTS',arm,sha(obj),build_id(exe),objroots,reloc,roots,flush=True)
    moved=work/'搬迁 & no source';shutil.copytree(dist,moved);shutil.rmtree(src);assert not src.exists()
    moved_layout=application_layout(moved,require_canonical=True);moved_layout.check_public_root(moved/stem)
    assert {k:sha(v) for k,v in check_artifacts(moved,m['artifacts'],moved_layout.relative_manifest,allow_omitted=True).items()}=={k:v['sha256'] for k,v in inv.items()}
    for repeat in (1,2):
        cwd=work/('run-'+str(repeat));cwd.mkdir();home=cwd/'home';home.mkdir();tmp=cwd/'tmp';tmp.mkdir();audit=cwd/'loader';audit.mkdir()
        env={'PATH':'','HOME':str(home),'TMPDIR':str(tmp),'TEMP':str(tmp),'TMP':str(tmp),'LC_ALL':'C.UTF-8','PYTHONHOME':'/absent','PYTHONPATH':'/absent','DOTNET_ROOT':'/absent','LD_DEBUG':'libs','LD_DEBUG_OUTPUT':str(audit/'ld')}
        actual=run([moved/stem],cwd,env,180);trace,=audit.glob('ld.*');tr=trace.read_bytes()
        assert eq(ref,actual) and tr and not re.search(rb'libpython|RyuPy[.]CPython|libcoreclr|libhostfxr',tr,re.I) and not list(tmp.iterdir())
        (receipts/(arm+'-'+str(repeat)+'-loader.txt')).write_bytes(tr)
        print('ACTUAL_PRODUCT_MOVED',arm,repeat,receipt(actual),flush=True)
    results[arm]={'executable_B':inv[stem]['size'],'dist_B':sum(v['size'] for v in inv.values()),'inventory':inv,'roots':roots,'object_roots':objroots,'object_relocations':reloc,'plan':plan,'pe':pe}
    dump(arm+'-receipt',results[arm])
    print('ACTUAL_PRODUCT_ARM',arm,results[arm]['executable_B'],results[arm]['dist_B'],roots,pe,flush=True)
p,d=results['package'],results['default']
assets=lambda r:{k:v for k,v in r['inventory'].items() if v['role'] not in ('native_executable','artifact_manifest_self') and not k.endswith('.dbg')}
assert assets(p)==assets(d)
assert all(p[k]<=.8*d[k] for k in ('executable_B','dist_B'))
print('ACTUAL_PACKAGE_SIZE_REDUCTION',{k:1-p[k]/d[k] for k in ('executable_B','dist_B')},flush=True)
# Independently verify real product strict refusal. No source fixture patched or
# removed to make a negative pass. Earlier compiler rejections separate.
negative=[]
for name in ('tomli','cap_alias','cap_reflect','cap_container','cap_module_arg','cap_callback','cap_native_member','cap_format_traversal','cap_metadata_read','cap_metadata_container','cap_metadata_rebind'):
    s=case/name;entry=s/(s/'entry.txt').read_text().strip();out=s/'denied'
    r=run([cli,'--native','--experimental-closed-native-package-registration',entry,'--mode','standalone','-o',out],s,refenv,180)
    assert r.returncode!=0 and not (out/(entry.stem+'.dist')).exists(),(name,receipt(r))
    row={'case':name,'receipt':receipt(r),'closed_proof_diagnostic':('显式包静态注册根' in r.stderr.decode(errors='replace') or 'closed package' in r.stderr.decode(errors='replace'))}
    if name in ('cap_module_arg','cap_native_member','cap_format_traversal'):assert 'closed package authority not proven' in r.stderr.decode(errors='replace'),row
    negative.append(row);dump('negative',negative);print('ACTUAL_PACKAGE_NEGATIVE',row,flush=True)
# Same-length scratch override is not a trusted embedded input.
override=top/'override';override.mkdir();fake=override/'RyuPy.Runtime.dll'
with fake.open('wb') as fh:fh.truncate(embedded.stat().st_size)
e=dict(refenv,RYUPY_RUNTIME_DIR=str(override));s=top/'override-source';entry=write_src(s)
r=run([cli,'--native','--experimental-closed-native-package-registration',entry,'--mode','standalone','-o',s/'denied'],s,e,180)
assert r.returncode!=0 and '外部Runtime覆盖' in r.stderr.decode(errors='replace') and not (s/'denied'/(entry.stem+'.dist')).exists()
print('ACTUAL_PACKAGE_OVERRIDE_REJECT',receipt(r),flush=True)

# More explicit CLI scope negatives; own synthetic paths only.
# Native provider/bundle conflicts are early CLI refusals, not deep proof.
own_manifest=top/'own-empty-manifest.json';own_manifest.write_text('{}')
scope_tests={
    'provider':(['--cpython-provider',own_manifest],'standalone'),
    'bundle-data':(['--bundle-data',own_manifest],'standalone'),
    'native-locales':(['--native-locales',own_manifest],'standalone'),
    'search-path':(['--search-path',top],'standalone'),
    'include-module':(['--include-module','wcwidth'],'standalone'),
    'legacy-profile-conflict':(['--experimental-closed-native-registration'],'standalone'),
    'onefile':([], 'onefile'),
    'jit-mode':([], 'jit'),
}
for name,(extra,mode) in scope_tests.items():
    source=top/('scope-'+name);entry=write_src(source);out=source/'denied'
    r=run([cli,'--native','--experimental-closed-native-package-registration',entry,'--mode',mode,'-o',out,*extra],source,refenv,180)
    assert r.returncode!=0 and not (out/(entry.stem+'.dist')).exists() and not (out/(entry.stem+'.onefile')).exists(),(name,receipt(r))
    print('ACTUAL_PACKAGE_SCOPE_NEGATIVE',name,receipt(r),flush=True)
