"""双 CP 原测试与真实入口全过之后才诊断固定 RyuPy 原生 JIT/目录AOT。"""
from common import *
import shutil,xml.etree.ElementTree as ET
ROOT=P.cwd().resolve()
sys.path[:0]=[str(ROOT/'tests'),str(ROOT/'tests/aot')]
from manifest_verify import image_header,no_duplicate_keys
from manifest_files import check_artifacts
from application_layout import application_layout
from runtime_dependencies import validate_runtime_dependencies
refs=read('cp-oracles')
assert len(refs)==4 and all(r['tcp'] for r in refs.values())
reference=refs['cp-3.12.13-direct-file']['semantic'];assert all(r['semantic']==reference for r in refs.values())
source_receipt=read('explicit-source-library');source_root=P(source_receipt['root']);modules=source_receipt['modules']
assert {p.name for p in source_root.iterdir()}=={n+'.py' for n in modules}
assert all(not p.is_symlink() and p.is_file() for p in source_root.iterdir())
assert all(sha(source_root/(n+'.py'))==v['sha256'] for n,v in modules.items())
cp_mime=read('cp-mime-oracles')['cp-3.12.13-direct-file']
def verify_mime(label):
    assert mime_provenance(sys.executable,label,'3.12.13')==cp_mime
    if source_root.exists():assert all(sha(source_root/(n+'.py'))==v['sha256'] for n,v in modules.items())
def exercise_native(label,command,cwd,assets,extra=None,timeout=240):
    try:return exercise(label,command,cwd,assets,extra,timeout)
    except AssertionError as exc:
        # Raw process/HTTP receipts already written by the common original harness.
        print('UTOS_NATIVE_BUSINESS_ASSERTION',label,repr(exc),flush=True)
        return {'tcp':False,'business_assertion':repr(exc),'tcp_acceptance':False}
def matches(label,result):
    if not result.get('tcp'):return
    result['matches_CP_semantic']=result['semantic']==reference
    result['matches_CP_header_versions']={ver:result['asset_content_types']==refs['cp-'+ver+'-direct-file']['asset_content_types'] for ver in ('3.12.7','3.12.13')}
    result['matches_CP_selected_business']=result['matches_CP_semantic'] and result['matches_CP_header_versions']['3.12.13']
    print('UTOS_ACTUAL_ASSET_TYPES',label,result['asset_content_types'],result['matches_CP_header_versions'],flush=True)
def source_plan(label,paths):
    assert paths,(label,'actual source-plan missing')
    for path in paths:
        report=json.loads(path.read_text());rows=report['modules']
        for n,v in modules.items():
            row=rows[n];assert row['provider']=='user_source' and row['status']=='source_selected' and row['registration']=='active' and row['catalog'] is None and row['version'] is None and row['provenance_authorized'] is False,row
            assert P(row['source'])==source_root/(n+'.py') and sha(P(row['source']))==v['sha256']
        for n in ('os','sys','stat','urllib.parse'):
            assert rows[n]['provider']=='csharp_runtime' and rows[n]['status']=='runtime_registered',rows[n]
        dump(label+'-source-plan',{'path':str(path),'sha256':sha(path),'modules':{n:rows[n] for n in (*modules,'os','sys','stat','urllib.parse')}})
        print('UTOS_EXPLICIT_SOURCE_PLAN',label,sha(path),flush=True)
verify_source()
assets=asset_bytes();schema=(UP/'app/backend/schema.sql').read_bytes();license_sha=sha(UP/'LICENSE')
entry=UP/'app/backend/server.py';stem=entry.stem;cli=ROOT/'target/release/ryupy'
req=WORK/'resources.json';req.write_text(json.dumps({'schema_version':1,'modules':[{'module':'app.backend','files':['schema.sql']},{'module':'app','files':['frontend/'+n for n in ASSETS]}]}))
# Default strict native JIT, original direct-file source (proved by both CP module/file actual TCP).
verify_mime('native-jit-mime-before')
jit=exercise_native('native-jit',[cli,'--native','run',entry,'-I',UP,'-I',source_root],UP,assets,timeout=360)
matches('native-jit',jit)
verify_mime('native-jit-mime-after')
dump('native-jit',jit);verify_source()
source_plan('native-jit',list(UP.rglob('*.source-plan.json')))
# Independent direct native standalone, existing explicit ordinary data contract only.
out=WORK/'native-build';cwd=WORK/'native-build-cwd';cwd.mkdir()
verify_mime('native-build-mime-before')
p=run([cli,'--native',entry,'--mode','standalone','-I',UP,'-I',source_root,'--resources',req,'-o',out],cwd,env_clean(),1200)
verify_mime('native-build-mime-after')
(proof:=PROOF/'aot.stdout.raw').write_bytes(p.stdout);(PROOF/'aot.stderr.raw').write_bytes(p.stderr)
report={'exit':p.returncode,'stdout_sha256':H(p.stdout),'stderr_sha256':H(p.stderr),'stdout_bytes':len(p.stdout),'stderr_bytes':len(p.stderr),'physical_dll':[str(x.relative_to(out)) for x in out.rglob('*.dll')] if out.exists() else [],'actual_ilc_rsp':[str(x.relative_to(out)) for x in out.rglob('*.ilc.rsp')] if out.exists() else []}
dump('aot-build',report)
source_plan('native-build',list(out.rglob('*.source-plan.json')))
print('UTOS_ACTUAL_AOT_BUILD',report,p.stderr.decode('utf8','replace')[-14000:],flush=True)
verify_source()
if p.returncode:
    assert not (out/(stem+'.dist')/stem).exists()
    print('UTOS_FIRST_WALL','jit_tcp',jit['tcp'],'real_aot',report,'moved=0, missing-resource=unreached, not acceptance',flush=True)
    sys.exit(0)
# No claim unless genuine product PE/NativeAOT and actual relocated server.
dist=out/(stem+'.dist');exe=dist/stem;image_header(exe,'linux-x64')
def dist_inventory(folder):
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
    inv={n:{'size':p.stat().st_size,'sha256':sha(p),'role':roles[n]} for n,p in a.items()}
    assert m['target']['rid']=='linux-x64' and m['toolchain']['sdk_version']=='10.0.404' and m['kind']=='ryupy-native-aot-artifact'
    assert not any(P(n).suffix in ('.py','.pyc','.dll') or 'libpython' in n.lower() or P(n).name=='cpython-provider.json' for n in inv)
    return m,inv
m,inv=dist_inventory(dist)
expected={'__main__','app','app.backend','app.backend.database','app.backend.seed','app.backend.migrate','app.backend.repositories.master_data','app.backend.repositories.system_repository','app.backend.repositories.timetable_repository','app.backend.services.bootstrap_service','app.backend.services.timetable_service','app.backend.algorithms.timetable_solver'}
expected.update(modules)
assert expected<=set(v['name'] for v in m['modules'])
resource_paths={'internal/resources/v1/modules/app/backend/schema.sql':H(schema)}
resource_paths.update({'internal/resources/v1/modules/app/frontend/'+n:H(b) for n,b in assets.items()})
for n,h in resource_paths.items():assert n in inv and inv[n]['sha256']==h,n
attempt,=list((out/(stem+'.build')).glob('attempt-*'))
project,=list(attempt.rglob('Host.csproj'));host=project.parent;xml=ET.parse(project)
host_name=xml.findtext('./PropertyGroup/AssemblyName') or ''
assert host_name.startswith('RyuPyAotHost_') and xml.findtext('./PropertyGroup/PublishAot')=='true'
refs_xml=xml.findall('./ItemGroup/Reference/HintPath');targets={P(v.text).name:(host/P(v.text)).resolve(strict=True) for v in refs_xml}
assert len(refs_xml)==2 and set(targets)=={stem+'.dll','RyuPy.Runtime.dll'} and all(p.is_relative_to(attempt) for p in targets.values())
payload,=list((ROOT/'target/release/build').glob('ryupy-driver-*/out/runtime_payload.rs'))
rt=(payload.parent/'dotnet-artifacts/bin/RyuPy.CPython/release/RyuPy.Runtime.dll').resolve(strict=True)
assert sha(rt)==sha(targets['RyuPy.Runtime.dll'])
rsp,=list(attempt.rglob('*.ilc.rsp'));actual={}
for line in rsp.read_text(encoding='utf-8-sig').splitlines():
    s=line.strip();ref=s.startswith('-r:');p=P(s.removeprefix('-r:').strip('"'));n=p.name
    assert n.lower()!='ryupy.cpython.dll' and 'libpython' not in n.lower()
    if n not in targets and n!=host_name+'.dll':continue
    assert n not in actual and ref==(n in targets)
    path=(host/p).resolve(strict=True);assert path.is_relative_to(attempt)
    if n in targets:assert sha(path)==sha(targets[n])
    actual[n]={'relative_path':path.relative_to(attempt).as_posix(),'sha256':sha(path)}
assert set(actual)=={*targets,host_name+'.dll'}
reader=WORK/'pe-reader';reader.mkdir()
for n in ('PeAudit.csproj','Program.cs'):shutil.copy2(ROOT/'tests/validation/foreach_pe_audit'/n,reader/n)
good(['dotnet','build',reader/'PeAudit.csproj','-c','Release','-o',reader/'binout'],reader,env_clean(),180)
data=json.loads(good(['dotnet',reader/'binout/PeAudit.dll',targets[stem+'.dll']],WORK,env_clean()))
assert data['Sha256'].lower()==sha(targets[stem+'.dll'])
methods={v['Name']:v for v in data['Methods']};regs={}
for method in methods.values():
    if '::__init_functions[' not in method['Name']:continue
    il=method['IL']
    for i,x in enumerate(il):
        if x['Op']!='call':continue
        arg=str(x['Arg']);assert not any(n in arg for n in ('RegisterStock','RegisterProvider','RyuPy.CPython')),arg
        kind=next((n for n in ('RegisterSourceLocated','RegisterRetryAwareSourceLocated','RegisterCallableRetrySourceLocated','RegisterInstanceSourceLocated') if arg.startswith('[RyuPy.Runtime]RyuPy.Runtime.PyModules::'+n+'[')),None)
        if not kind:continue
        t=il[i-(9 if kind=='RegisterInstanceSourceLocated' else 16):i]
        assert t[0]['Op']=='ldstr'
        initializer=t[7 if kind=='RegisterInstanceSourceLocated' else 8]
        assert initializer['Op']=='ldftn' and initializer['Arg'] in methods and methods[initializer['Arg']]['IL']
        name=t[0]['Arg'];assert name not in regs
        regs[name]={'registration':kind,'initializer':initializer['Arg']}
assert expected<=set(regs),regs.keys()
license_present=any(v['sha256']==license_sha for v in inv.values())
dump('physical-aot',{'inventory':inv,'real_registrations':regs,'ILC_rsp_sha256':sha(rsp),'real_refs':actual,'license_exact_present':license_present})
print('UTOS_ACTUAL_PE_ILC',len(regs),sha(rsp),'license exact present',license_present,flush=True)
# Do not upload upstream sources or GPL native executable. Only private diagnostic relocation.
dest=WORK/'搬迁 UTOS Native';shutil.move(dist,dest)
verify_source();shutil.rmtree(UP);shutil.rmtree(source_root);shutil.rmtree(out)
assert not UP.exists() and not entry.exists() and not source_root.exists() and not out.exists()
assert dist_inventory(dest)==(m,inv)
empty=WORK/'moved-empty-cwd';empty.mkdir();home=WORK/'moved-home';home.mkdir();tmp=WORK/'moved-tmp';tmp.mkdir()
audit=PROOF/'moved-loader';audit.mkdir()
extra={'PATH':'','HOME':str(home),'TMPDIR':str(tmp),'TEMP':str(tmp),'TMP':str(tmp),'PYTHONHOME':'/absent','PYTHONPATH':'/absent','DOTNET_ROOT':'/absent','LD_DEBUG':'libs','LD_DEBUG_OUTPUT':str(audit/'ld')}
verify_mime('native-moved-mime-before')
moved=exercise_native('native-moved',[dest/stem],empty,assets,extra,timeout=120)
verify_mime('native-moved-mime-after')
rawfiles=list(audit.glob('ld.*'))
assert rawfiles and all(p.stat().st_size>0 for p in rawfiles)
raw=b''.join(p.read_bytes() for p in rawfiles)
assert b'transferring control:' in raw and not re.search(rb'libpython|RyuPy[.]CPython|libcoreclr|libhostfxr',raw,re.I)
assert dist_inventory(dest)==(m,inv)
moved['loader_sha256']=H(raw)
matches('native-moved',moved)
dump('native-moved',moved)
if moved['tcp'] and moved['matches_CP_selected_business']:
    for suffix,resource in [('schema','app/backend/schema.sql'),('asset','app/frontend/index.html')]:
        neg=WORK/('missing-'+suffix);shutil.copytree(dest,neg)
        (neg/'internal/resources/v1/modules'/resource).unlink()
        dbdir=WORK/('missing-'+suffix+'-db');dbdir.mkdir()
        label='moved-missing-'+suffix
        p,own,out,err,exit_info=start(label,[neg/stem],empty,dbdir,extra,timeout=60)
        if suffix=='schema':
            if own:
                stop(label,p,own,out,err)
                raise AssertionError('missing original schema still listened')
            assert exit_info and exit_info['exit']!=0
        else:
            assert own or (exit_info and exit_info['exit']!=0)
            if own:
                try:request(label,own['port'],'GET','/',404)
                finally:stop(label,p,own,out,err)
        assert dist_inventory(dest)==(m,inv)
print('UTOS_FIRST_WALL','moved TCP',moved['tcp'],'CP business equality',moved.get('matches_CP_selected_business'),'LICENSE',license_present,'not whole backend qualification',flush=True)
