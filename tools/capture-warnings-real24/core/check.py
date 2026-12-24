"""Exact accepted v35 logging.captureWarnings baseline; all behavior diagnostic only; only diagnostic, NO product changes."""
import hashlib,json,os,pathlib,re,shutil,subprocess as sp,sys
import xml.etree.ElementTree as ET
P=pathlib.Path;root=P.cwd().resolve()
sys.path[:0]=[str(root/'tests'),str(root/'tests/aot')]
from manifest_verify import image_header,no_duplicate_keys
from manifest_files import check_artifacts
from application_layout import application_layout
from runtime_dependencies import validate_runtime_dependencies
base=os.environ['BASE'];tree=os.environ['TREE']
work=P(os.environ['WORKROOT']).resolve();work.mkdir(exist_ok=True)
proof=work/'receipts';proof.mkdir()
source=work/'inputs';source.mkdir()
launch=work/'console';launch.mkdir()
cli=root/'target/release/ryupy';cp=P(sys.executable)
env={k:v for k,v in os.environ.items() if not k.startswith(('PYTHON','RYUPY_','LD_','DYLD_','VIRTUAL_ENV','CONDA_PREFIX'))}
env.update(PYTHONUTF8='1',PYTHONIOENCODING='utf-8',PYTHONHASHSEED='0',PYTHONDONTWRITEBYTECODE='1',PYTHON_COLORS='0',TZ='UTC',LC_ALL='C.UTF-8')
def H(b):return hashlib.sha256(b).hexdigest()
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def run(cmd,cwd,e=env,input=b'',timeout=240):
    try:return sp.run(list(map(str,cmd)),cwd=cwd,env=e,input=input,capture_output=True,timeout=timeout)
    except sp.TimeoutExpired as e:raise RuntimeError(('actual timeout',list(map(str,cmd)),e.stdout,e.stderr)) from e
def good(cmd,cwd,e=env,timeout=240):
    r=run(cmd,cwd,e,timeout=timeout);assert r.returncode==0,(cmd,r.returncode,r.stdout,r.stderr);return r.stdout
def dump(name,obj):
    (proof/(name+'.json')).write_text(json.dumps(obj,ensure_ascii=False,indent=2,sort_keys=True)+'\n',encoding='utf-8')
def report(label,r):
    (proof/(label+'.stdout.raw')).write_bytes(r.stdout)
    (proof/(label+'.stderr.raw')).write_bytes(r.stderr)
    row={'exit':r.returncode,'stdout_B':len(r.stdout),'stdout_sha256':H(r.stdout),'stderr_B':len(r.stderr),'stderr_sha256':H(r.stderr),
         'stdout':r.stdout.decode('utf-8','backslashreplace')[-1200:],'stderr':r.stderr.decode('utf-8','backslashreplace')[-2200:]}
    print('WARN_CAPTURE_BASELINE_ACTUAL',label,json.dumps(row,ensure_ascii=False),flush=True)
    return row
def equal(a,b):return (a.returncode,a.stdout,a.stderr)==(b.returncode,b.stdout,b.stderr)
def classification(p,q):
    if equal(p,q):return 'byte-exact-CP312'
    if p.returncode and b"has no attribute 'captureWarnings'" in p.stderr:return 'actual-captureWarnings-missing'
    if p.returncode and b'replacing warnings.showwarning is not supported' in p.stderr:return 'historical-public-hook-replacement-guard'
    return 'actual-other-difference'
def source_rows(folder):
    return {p.relative_to(folder).as_posix():sha(p) for p in folder.rglob('*') if p.is_file()}
assert good(['git','rev-parse','HEAD'],root).decode().strip()==base
assert good(['git','rev-parse','HEAD^{tree}'],root).decode().strip()==tree
assert good(['dotnet','--version'],root).strip()==b'10.0.404'
cp39=P(os.environ['CP39'])
for py,v in ((cp,'3.12.13'),(cp39,'3.9.25')):
    assert good([py,'-IS','-c','import platform,sys; print(sys.implementation.name,platform.python_version())'],work).decode().strip()=='cpython '+v
harness=P(__file__).resolve().parents[3]
fixture=P(__file__).resolve().parent
for n in ('capture_worker.py','entry.py'):
    p=fixture/n
    assert p.is_file() and not p.is_symlink()
    assert good(['git','hash-object',p],harness).strip()==good(['git','rev-parse','HEAD:'+p.relative_to(harness).as_posix()],harness).strip()
    shutil.copy2(p,(launch if n=='entry.py' else source)/n)
entry=launch/'entry.py'
snapshot=source_rows(source);launcher_snapshot=source_rows(launch)
def verify_inputs(label):
    assert source_rows(source)==snapshot
    rows=source_rows(launch)
    assert {n:rows.get(n) for n in launcher_snapshot}==launcher_snapshot
    generated={n:h for n,h in rows.items() if n not in launcher_snapshot}
    assert all(n.startswith('__pycache__/entry/') for n in generated)
    assert all(not p.is_symlink() for p in launch.rglob('*'))
    dump(label,{'source':snapshot,'launcher':launcher_snapshot,'jit_cache':generated})
    print('WARN_CAPTURE_INPUT_BYTES',label,'source',len(snapshot),'launcher',len(launcher_snapshot),'generated',len(generated),flush=True)
cp_env=dict(env,PYTHONPATH=str(source),PYTHONNOUSERSITE='1')
modes=['old-default','old-record','old-null','toggle','lazy-null','context-record-first','context-capture-first','context-non-record','stderr-none','format-order','rebind-getLogger','rebind-nonempty','source-format','public-hook']
oracles={};reports={}
dump('source-identity',{'head':base,'tree':tree,'source_hashes':snapshot,'entry_sha256':sha(entry),'CLI_sha256':sha(cli),'CP39':good([cp39,'--version'],work).decode().strip(),'CP312':good([cp,'--version'],work).decode().strip(),'kind':'strict native default; test-only captureWarnings baseline'})
def cwd_for(label):
    p=work/label;p.mkdir();return p
for mode in modes:
    rs={}
    for label,py in (('cp39',cp39),('cp312',cp)):
        tag=label+'-'+mode
        r=run([py,'-SB',entry,mode],cwd_for(tag),cp_env)
        reports[tag]=report(tag,r)
        assert r.returncode==0 and not r.stderr,(tag,r.returncode,r.stderr)
        rs[label]=r
    oracles[mode]=rs
    reports['cp-differential-'+mode]={'both_equal':equal(rs['cp39'],rs['cp312'])}
    p=run([cli,'--native','run',entry,'-I',source,'--',mode],cwd_for('jit-'+mode),env,timeout=480)
    reports['jit-'+mode]=dict(report('jit-'+mode,p),CP39=equal(p,rs['cp39']),CP312=equal(p,rs['cp312']),classification=classification(p,rs['cp312']))
verify_inputs('after-jit')
dump('cp-and-jit',reports)
out=work/'aot-build';build_cwd=cwd_for('aot-build-cwd');stem='entry'
r=run([cli,'--native',entry,'--mode','standalone','-I',source,'-o',out],build_cwd,env,timeout=1200)
build=report('aot-build',r);dump('aot-build-status',build)
verify_inputs('after-compile')
if r.returncode:
    assert not (out/'entry.dist/entry').exists()
    print('WARN_CAPTURE_BASELINE_FINAL',json.dumps({'modes':len(modes),'native_moved':0,'aot_build_exit':r.returncode,'actual_diagnostic':True,'product_accepted':False}),flush=True)
    sys.exit(0)
dist=out/'entry.dist';stem='entry';exe=dist/stem;image_header(exe,'linux-x64')
def inventory(folder):
    lay=application_layout(folder,require_canonical=True);lay.check_public_root(folder/stem)
    m=json.loads(lay.manifest.read_text(),object_pairs_hook=no_duplicate_keys)
    assert lay.entry_kind=='native_aot' and lay.entry_name==stem
    lay.check_artifact_paths(m['artifacts']);validate_runtime_dependencies(m['artifacts'],'linux-x64')
    a=check_artifacts(folder,m['artifacts'],lay.relative_manifest,allow_omitted=True)
    disk={}
    for p in folder.rglob('*'):
        assert not p.is_symlink(),p
        if p.is_file():disk[p.relative_to(folder).as_posix()]=p
        else:assert p.is_dir(),p
    assert set(a)==set(disk)
    roles={v['relative_path']:v['role'] for v in m['artifacts']};roles[lay.relative_manifest]='artifact_manifest_self'
    i={n:{'size':p.stat().st_size,'sha256':sha(p),'role':roles[n]} for n,p in a.items()}
    assert m['target']['rid']=='linux-x64' and m['toolchain']['sdk_version']=='10.0.404' and m['kind']=='ryupy-native-aot-artifact'
    assert not any(P(n).suffix in ('.py','.pyc','.dll') or 'libpython' in n.lower() or P(n).name=='cpython-provider.json' for n in i)
    return m,i
m,inv=inventory(dist)
mods={v['name']:v for v in m['modules']}
expected={'__main__','capture_worker'}
assert expected==set(mods)
attempt,=list((out/(stem+'.build')).glob('attempt-*'))
project,=list(attempt.rglob('Host.csproj'));host=project.parent;xml=ET.parse(project)
host_name=xml.findtext('./PropertyGroup/AssemblyName') or ''
assert host_name.startswith('RyuPyAotHost_') and xml.findtext('./PropertyGroup/PublishAot')=='true'
refs=xml.findall('./ItemGroup/Reference/HintPath')
targets={P(v.text).name:(host/P(v.text)).resolve(strict=True) for v in refs}
assert len(refs)==2 and set(targets)=={stem+'.dll','RyuPy.Runtime.dll'} and all(p.is_relative_to(attempt) for p in targets.values())
payload,=list((root/'target/release/build').glob('ryupy-driver-*/out/runtime_payload.rs'))
runtime=(payload.parent/'dotnet-artifacts/bin/RyuPy.CPython/release/RyuPy.Runtime.dll').resolve(strict=True)
assert sha(runtime)==sha(targets['RyuPy.Runtime.dll'])
rsp,=list(attempt.rglob('*.ilc.rsp'));actual={}
for line in rsp.read_text(encoding='utf-8-sig').splitlines():
    s=line.strip();ref=s.startswith('-r:');p=P(s.removeprefix('-r:').strip('"'));n=p.name
    assert n.lower()!='ryupy.cpython.dll' and 'libpython' not in n.lower()
    if n not in targets and n!=host_name+'.dll':continue
    assert n not in actual and ref==(n in targets)
    path=(host/p).resolve(strict=True);assert path.is_relative_to(attempt)
    if n in targets:assert sha(path)==sha(targets[n])
    actual[n]={'relative_path':path.relative_to(attempt).as_posix(),'sha256':sha(path)}
assert set(actual)=={*targets,host_name+'.dll'} and (host/'sdk.version').read_text(encoding='utf-8-sig').strip()=='10.0.404'
pebuild=work/'pe-reader';pebuild.mkdir()
for n in ('PeAudit.csproj','Program.cs'):shutil.copy2(root/'tests/validation/foreach_pe_audit'/n,pebuild/n)
good(['dotnet','build',pebuild/'PeAudit.csproj','-c','Release','-o',pebuild/'binout'],pebuild,env,180)
pepath=targets[stem+'.dll'];data=json.loads(good(['dotnet',pebuild/'binout/PeAudit.dll',pepath],work))
assert data['Sha256'].lower()==sha(pepath)
methods={v['Name']:v for v in data['Methods']}
def call(v,n):return v['Op']=='call' and str(v['Arg']).startswith('[RyuPy.Runtime]RyuPy.Runtime.PyModules::'+n+'[')
def delegate(v):assert v['Op']=='ldftn' and v['Arg'] in methods;return v['Arg']
def ctor(v,n):assert v['Op']=='newobj' and str(v['Arg']).startswith('[RyuPy.Runtime]RyuPy.Runtime.'+n+'::.ctor['),v
regs={};actual_calls=[]
for method in methods.values():
    if '::__init_functions[' not in method['Name']:continue
    il=method['IL']
    for i,x in enumerate(il):
        if x['Op']=='call':
            actual_calls.append(x['Arg'])
            assert not any(n in str(x['Arg']) for n in ('RegisterStock','RegisterProvider','RyuPy.CPython')),x
        kind=next((n for n in ('RegisterSourceLocated','RegisterRetryAwareSourceLocated','RegisterCallableRetrySourceLocated','RegisterInstanceSourceLocated') if call(x,n)),None)
        if not kind:continue
        if kind=='RegisterInstanceSourceLocated':
            t=il[i-9:i];assert len(t)==9 and t[0]['Op']=='ldstr' and t[6]['Op']=='ldnull'
            name=t[0]['Arg'];initializer=delegate(t[7]);ctor(t[8],'PyModuleExecute')
            detail={'registration':kind,'initializer':initializer,'actual_args':t}
        else:
            t=il[i-16:i];assert len(t)==16 and [v['Op'] for v in t[:5]]==['ldstr','ldstr','ldstr','ldc.i8','ldstr']
            name=t[0]['Arg'];assert t[7]['Op']==t[10]['Op']==t[13]['Op']=='ldnull'
            initializer,get,setter=[delegate(t[j]) for j in (8,11,14)]
            for j,n in [(9,'PyModuleInit'),(12,'PyModuleGet'),(15,'PyModuleSet')]:ctor(t[j],n)
            detail={'registration':kind,'initializer':initializer,'getter':get,'setter':setter,'actual_args':t}
        assert name not in regs;regs[name]=detail
assert expected==set(regs),regs.keys()
assert all(n in mods for n in regs)
# Exact real Init MethodDef exists for each declared business module; no source wrapper stand-in.
for n in expected:
    assert len(methods[regs[n]['initializer']]['IL'])>0
# Record actual static import and capture API lookup sites in emitted IL.
lookup_sites={}
for method in methods.values():
    il=method['IL']
    for i,x in enumerate(il):
        key=x.get('Arg')
        if x['Op']=='ldstr' and key in ('captureWarnings','logging','warnings','showwarning'):
            lookup_sites.setdefault(key,[]).append({'method':method['Name'],'subsequent_IL':il[i:i+5]})
assert all(k in lookup_sites for k in ('captureWarnings','logging','warnings')),lookup_sites.keys()
dump('actual-api-sites',lookup_sites)
aot={'ILC_rsp_sha256':sha(rsp),'host_csproj_sha256':sha(project),'real_input_references':actual,'module_registrations':regs,'artifact_inventory':inv,
     'native_entry_sha256':sha(exe)}
dump('actual-aot',aot);dump('actual-pe',data)
shutil.copy2(project,proof/'actual-Host.csproj');shutil.copy2(rsp,proof/'actual.ilc.rsp')
print('WARN_CAPTURE_ACTUAL_PE_ILC',json.dumps({'required':{k:regs[k]['registration'] for k in expected},'actual_ilc':aot['ILC_rsp_sha256'],'native_entry_sha256':sha(exe)},ensure_ascii=False),flush=True)
dest=work/'搬迁 capture warnings';shutil.move(dist,dest)
shutil.rmtree(out);shutil.rmtree(source);shutil.rmtree(launch)
assert not out.exists() and not source.exists() and not launch.exists()
for n in ('capture_worker.py','entry.py'):
    (fixture/n).unlink()
    assert not (fixture/n).exists()
assert inventory(dest)==(m,inv)
for mode in modes:
    label='moved-'+mode;cwd=cwd_for(label)
    home=cwd_for(label+'-home');tmp=cwd_for(label+'-tmp')
    audit=proof/(label+'-loader');audit.mkdir()
    e=dict(env,PATH='',HOME=str(home),TMPDIR=str(tmp),TEMP=str(tmp),TMP=str(tmp),PYTHONHOME='/absent',PYTHONPATH='/absent',DOTNET_ROOT='/absent',LD_DEBUG='libs',LD_DEBUG_OUTPUT=str(audit/'ld'))
    p=run([dest/stem,mode],cwd,e,timeout=180)
    ld=sorted(audit.glob('ld.*'))
    assert len(ld)==1 and ld[0].stat().st_size>0
    raw=ld[0].read_bytes();assert b'transferring control:' in raw and not re.search(rb'libpython|RyuPy[.]CPython|libcoreclr|libhostfxr',raw,re.I)
    assert not list(tmp.iterdir()) and inventory(dest)==(m,inv)
    reports[label]=dict(report(label,p),CP39=equal(p,oracles[mode]['cp39']),CP312=equal(p,oracles[mode]['cp312']),classification=classification(p,oracles[mode]['cp312']),actual_loader_sha256=H(raw))
dump('actual-moved-differential',reports)
print('WARN_CAPTURE_BASELINE_FINAL',json.dumps({'modes':len(modes),'cp_equal':sum(reports['cp-differential-'+mode]['both_equal'] for mode in modes),'jit_CP312':[mode for mode in modes if reports['jit-'+mode]['CP312']],'moved_CP312':[mode for mode in modes if reports['moved-'+mode]['CP312']],'jit_CP39':[mode for mode in modes if reports['jit-'+mode]['CP39']],'moved_CP39':[mode for mode in modes if reports['moved-'+mode]['CP39']],'native_moved':len(modes),'classified_moved':{mode:reports['moved-'+mode]['classification'] for mode in modes},'classified_jit':{mode:reports['jit-'+mode]['classification'] for mode in modes},'actual_diagnostic':True,'product_accepted':False}),flush=True)
