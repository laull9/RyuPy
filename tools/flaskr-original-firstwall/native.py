"""原 Flaskr 与双独立CP对照后才尝试严格默认原生入口；仅诊断。"""
import hashlib,json,os,pathlib,re,shutil,subprocess as sp,sys
import xml.etree.ElementTree as ET
P=pathlib.Path;root=P.cwd().resolve();work=P(os.environ['WORKROOT']).resolve();proof=work/'receipts'
sys.path[:0]=[str(root/'tests'),str(root/'tests/aot')]
from manifest_verify import image_header,no_duplicate_keys
from manifest_files import check_artifacts
from application_layout import application_layout
from runtime_dependencies import validate_runtime_dependencies
def H(b):return hashlib.sha256(b).hexdigest()
def sha(p):return H(p.read_bytes())
def dump(n,o):(proof/(n+'.json')).write_text(json.dumps(o,ensure_ascii=False,indent=2,sort_keys=True)+'\n')
def read(n):return json.loads((proof/(n+'.json')).read_text())
inputs=read('inputs');oracles=read('oracles');before=read('immutable')
assert len(oracles)==20 and all(v['exit']==v['stderr_bytes']==0 for v in oracles.values())
assert len(before)>0
def verify_inputs():
    now={p.relative_to(work/'inputs').as_posix():sha(p) for p in (work/'inputs').rglob('*') if p.is_file()}
    assert before==now,'original sources/archives changed'
    assert sha(P(inputs['entry']))==inputs['entry_sha256'] and sha(P(inputs['seed']))==inputs['seed_sha256']
verify_inputs()
entry=P(inputs['entry']);stem=entry.stem;seed=P(inputs['seed']);tutorial=P(inputs['tutorial'])
original_css=(tutorial/'flaskr/static/style.css').read_bytes()
selected=['schema.sql','static/style.css']+[p.relative_to(tutorial/'flaskr').as_posix() for p in sorted((tutorial/'flaskr/templates').rglob('*.html'))]
assert len(selected)==8
resource_bytes={n:sha(tutorial/'flaskr'/n) for n in selected}
request=work/'resources.json';request.write_text(json.dumps({'schema_version':1,'modules':[{'module':'flaskr','files':selected}]}))
cli=root/'target/release/ryupy'
args=[x for p in inputs['normal'] for x in ('-I',p)]
env={k:v for k,v in os.environ.items() if not k.startswith(('PYTHON','RYUPY_','LD_','DYLD_','VIRTUAL_ENV','CONDA_PREFIX'))}
env.update(PYTHONUTF8='1',PYTHONIOENCODING='utf-8',PYTHONHASHSEED='0',PYTHONDONTWRITEBYTECODE='1',PYTHON_COLORS='0',TZ='UTC',LC_ALL='C.UTF-8')
def run(cmd,cwd,e=env,timeout=240):
    return sp.run([str(x) for x in cmd],cwd=cwd,env=e,capture_output=True,timeout=timeout)
def good(cmd,cwd,e=env,timeout=240):
    p=run(cmd,cwd,e,timeout);assert p.returncode==0,(cmd,p.stdout,p.stderr);return p.stdout
def report(label,p):
    (proof/(label+'.stdout.raw')).write_bytes(p.stdout);(proof/(label+'.stderr.raw')).write_bytes(p.stderr)
    row={'exit':p.returncode,'stdout_sha256':H(p.stdout),'stderr_sha256':H(p.stderr),'stdout_bytes':len(p.stdout),'stderr_bytes':len(p.stderr)}
    error=p.stderr.decode('utf8','replace')
    print('FLASK_NATIVE_ACTUAL',label,json.dumps(row),error[-10000:],flush=True)
    return row
cases=('hello','anonymous','static','index','login','update','create','delete','author','missing')
results={}
def business(label,case,cmd,e=env):
    cwd=work/label;cwd.mkdir()
    p=run([*cmd,seed,cwd/'test.sqlite',case],cwd,e,480)
    row=report(label,p);row['cp312_exact']=row==oracles['cp-3.12.13-'+case]
    row['cp39_exact']=all(row.get(k)==v for k,v in oracles['cp-3.9.25-'+case].items())
    if case=='static' and p.returncode==0:
        row['actual_static_bytes_equal']=(cwd/'asset.raw').read_bytes()==original_css
    if (cwd/'dynamic.txt').is_file():shutil.copyfile(cwd/'dynamic.txt',proof/(label+'.dynamic.txt'))
    results[label]=row;dump('native-results',results);return p
for case in cases:
    p=business('jit-'+case,case,[cli,'--native','run',entry,*args,'--'])
    verify_inputs()
    if p.returncode:break
# One actual direct standalone separately; no alternate provider, no special module enablement.
out=work/'aot-build';cwd=work/'aot-build-cwd';cwd.mkdir()
p=run([cli,'--native',entry,'--mode','standalone',*args,'--resources',request,'-o',out],cwd,env,1200)
row=report('aot-build',p)
row['physical_dll']=[str(p.relative_to(out)) for p in out.rglob('*.dll')] if out.exists() else []
row['actual_ILC_rsp']=[str(p.relative_to(out)) for p in out.rglob('*.ilc.rsp')] if out.exists() else []
dump('aot-build',row);verify_inputs()
if p.returncode:
    assert not (out/(stem+'.dist')/stem).exists()
    print('FLASK_FIRST_WALL_DIAGNOSTIC','jit',len(results),'aot',row,'moved=0','not acceptance',flush=True)
    sys.exit(0)
# Real physical PE/ILC/manifest audit only if actually built.
dist=out/(stem+'.dist');exe=dist/stem;image_header(exe,'linux-x64')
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
    inv={n:{'size':p.stat().st_size,'sha256':sha(p),'role':roles[n]} for n,p in a.items()}
    assert m['target']['rid']=='linux-x64' and m['toolchain']['sdk_version']=='10.0.404' and m['kind']=='ryupy-native-aot-artifact'
    assert not any(P(n).suffix in ('.py','.pyc','.dll') or 'libpython' in n.lower() or P(n).name=='cpython-provider.json' for n in inv)
    return m,inv
m,inv=inventory(dist)
mods={v['name']:v for v in m['modules']}
expected={'__main__','flaskr','flaskr.db','flaskr.auth','flaskr.blog','flask','jinja2','werkzeug','markupsafe'}
assert expected<=set(mods),mods.keys()
for n,h in resource_bytes.items():
    path='internal/resources/v1/modules/flaskr/'+n
    assert path in inv and inv[path]['sha256']==h,(n,path)
license_presence={filename:{p:any(v['sha256']==h for v in inv.values()) for p,h in files.items()} for filename,files in inputs['licenses'].items()}
attempt,=list((out/(stem+'.build')).glob('attempt-*'))
project,=list(attempt.rglob('Host.csproj'));host=project.parent;xml=ET.parse(project)
host_name=xml.findtext('./PropertyGroup/AssemblyName') or ''
assert host_name.startswith('RyuPyAotHost_') and xml.findtext('./PropertyGroup/PublishAot')=='true'
refs=xml.findall('./ItemGroup/Reference/HintPath');targets={P(v.text).name:(host/P(v.text)).resolve(strict=True) for v in refs}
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
assert set(actual)=={*targets,host_name+'.dll'}
reader=work/'pe-reader';reader.mkdir()
for n in ('PeAudit.csproj','Program.cs'):shutil.copy2(root/'tests/validation/foreach_pe_audit'/n,reader/n)
good(['dotnet','build',reader/'PeAudit.csproj','-c','Release','-o',reader/'binout'],reader,env,180)
data=json.loads(good(['dotnet',reader/'binout/PeAudit.dll',targets[stem+'.dll']],work))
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
        regs[name]={'registration':kind,'actual_args':t,'initializer':initializer['Arg']}
assert expected<=set(regs),regs.keys()
dump('physical-aot',{'manifest':m,'inventory':inv,'expected_modules':sorted(expected),'real_registration':regs,'real_ILC_sha256':sha(rsp),'real_refs':actual,'licenses_exact_presence':license_presence})
dump('actual-pe',data)
shutil.copy2(rsp,proof/'actual.ilc.rsp')
print('FLASK_AOT_PHYSICAL',len(regs),'ILC',sha(rsp),'license_presence',license_presence,flush=True)
dest=work/'搬迁 Flaskr Native';shutil.move(dist,dest)
# Delete all actual private source/archives/extracted dependency and build trees.
verify_inputs();shutil.rmtree(work/'inputs');shutil.rmtree(work/'launch');shutil.rmtree(out)
assert not (work/'inputs').exists() and not entry.exists() and not out.exists()
assert inventory(dest)==(m,inv)
def moved(label,case,folder):
    audit=proof/(label+'-loader');audit.mkdir()
    home=work/(label+'-home');home.mkdir();tmp=work/(label+'-tmp');tmp.mkdir()
    e=dict(env,PATH='',HOME=str(home),TMPDIR=str(tmp),TEMP=str(tmp),TMP=str(tmp),PYTHONHOME='/absent',PYTHONPATH='/absent',DOTNET_ROOT='/absent',LD_DEBUG='libs',LD_DEBUG_OUTPUT=str(audit/'ld'))
    p=business(label,case,[folder/stem],e)
    ld,=list(audit.glob('ld.*'));raw=ld.read_bytes()
    assert b'transferring control:' in raw and not re.search(rb'libpython|RyuPy[.]CPython|libcoreclr|libhostfxr',raw,re.I)
    assert not list(tmp.iterdir())
    return p
for case in cases:
    p=moved('moved-'+case,case,dest)
    assert inventory(dest)==(m,inv)
    if p.returncode:break
# Negative only after actual original resource success, not a fabricated unsupported pass.
for case,name in [('hello','schema.sql'),('index','templates/blog/index.html')]:
    if results.get('moved-'+case,{}).get('exit')!=0:continue
    neg=work/('missing-resource-'+case);shutil.copytree(dest,neg)
    (neg/'internal/resources/v1/modules/flaskr'/name).unlink()
    p=moved('missing-deployed-'+case,case,neg)
    assert p.returncode!=0,('missing resource unexpectedly accepted',name)
    assert inventory(dest)==(m,inv)
print('FLASK_FIRST_WALL_DIAGNOSTIC','real_moved',sum(k.startswith('moved-') for k in results),'licenses',license_presence,'not acceptance',flush=True)
