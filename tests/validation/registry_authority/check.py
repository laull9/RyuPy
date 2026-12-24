"""Actual f31 ordinary-native dynamic authority and missing import controls, no production change."""
import hashlib,json,os,re,shutil,subprocess as sp,sys
from pathlib import Path as P
root=P.cwd();top=P(os.environ['WORKROOT']);receipts=top/'receipts';receipts.mkdir()
env={k:v for k,v in os.environ.items() if not k.startswith(('RYUPY_','PYTHONPATH','PYTHONHOME','PYTHONWARNINGS','LD_DEBUG','LD_LIBRARY_PATH'))}
env.update(PYTHONHASHSEED='0',PYTHONDONTWRITEBYTECODE='1')
def run(cmd,cwd=top,e=env,limit=1200):return sp.run(cmd,cwd=cwd,env=e,capture_output=True,timeout=limit)
def good(cmd,cwd=top,e=env,limit=1200):
    x=run(cmd,cwd,e,limit);assert x.returncode==0,(cmd,x.stdout[-1000:],x.stderr[-1000:]);return x.stdout
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def obs(r):return {'exit':r.returncode,'stdout':r.stdout.decode('utf-8','backslashreplace'),'stderr':r.stderr.decode('utf-8','backslashreplace')}
def dump(n,x):(receipts/(n+'.json')).write_text(json.dumps(x,ensure_ascii=False,indent=2)+'\n')
def equal(a,b):return (a.returncode,a.stdout,a.stderr)==(b.returncode,b.stdout,b.stderr)
payload,=list((root/'target/release/build').glob('ryupy-driver-*/out/runtime_payload.rs'))
decl,=[l for l in payload.read_text().splitlines() if l.startswith('("RyuPy.Runtime.dll", include_bytes!(')]
runtime=P(json.loads(decl.removeprefix('("RyuPy.Runtime.dll", include_bytes!(').removesuffix(')),').strip()))
assert runtime.is_file()
lexical=(payload.parent/'runtime_registry.rs').read_text()
literal={}
for name,source in re.findall(r'\("([A-Za-z0-9_.]+)", "([^"]+)"\)',lexical): literal.setdefault(name,[]).append(source)
assert literal
(receipts/'runtime-registry-lexical.rs').write_text(lexical)
host=top/'host';shutil.copytree(root/'tests/validation/registry_authority/host',host)
good(['dotnet','build',host/'Registry.csproj','-c','Release','-p:RuntimeDir='+str(runtime.parent)])
hostout=host/'bin/Release/net10.0'
assert sha(hostout/'RyuPy.Runtime.dll')==sha(runtime)
censuses={}
for kind in ('base','full','closed'):
    for flag in ('0','1') if kind=='base' else ('0',):
        wd=top/('census-'+kind+'-'+flag);wd.mkdir()
        # Own unrelated source files present on disk before runtime starts: do not imply compiled source ownership.
        pkg=wd/'registry_absent_probe';pkg.mkdir();(pkg/'__init__.py').write_text('marker="external fixture"\n');(pkg/'child.py').write_text('marker="external child"\n')
        actual=good(['dotnet',hostout/'Registry.dll',kind],wd,{**env,'RYUPY_TEST_UUID_VALUES':flag})
        row=json.loads(actual)
        assert row['mode']==kind and all(v.startswith('PyModuleNotFoundError:') for v in row['absence'].values())
        row['lexical_only']=sorted(set(literal)-set(row['registry']));row['runtime_only']=sorted(set(row['registry'])-set(literal))
        censuses[kind+'-'+flag]=row
        print('ACTUAL_REGISTRY_CENSUS',kind,flag,sha(runtime),json.dumps(row,ensure_ascii=False),flush=True)
dump('census',censuses)
assert censuses['base-0']['registry']==censuses['base-1']['registry']
assert censuses['closed-0']['registry']==['builtins','math','sys']
assert set(censuses['base-0']['registry'])<=set(censuses['full-0']['registry'])
# Actual two ordinary imports have equal oracle only at compile-time source conditions.
sys.path.insert(0,str(root/'tests'));sys.path.insert(0,str(root/'tests/aot'))
from application_layout import application_layout
from manifest_files import check_artifacts
from manifest_verify import no_duplicate_keys
cli=root/'target/release/ryupy';cp={'3.12':P(sys.executable),'3.9':P(os.environ['CP39'])}
fallback=b'try:\n    from registry_absent_probe.child import marker\n    print("present", marker)\nexcept ImportError:\n    print("missing")\n'
alias=b'import sys\nimport math\nsys.modules["registry_absent_alias"] = math\ntry:\n    from registry_absent_alias import sqrt\n    print("alias", sqrt(81))\nexcept ImportError:\n    print("missing")\n'
results={}
for name,script,has_source in [('absent',fallback,False),('hard_present',fallback,True),('dynamic_alias',alias,False)]:
    case=top/('control-'+name);case.mkdir();src=case/'src';src.mkdir();entry=src/'main.py';entry.write_bytes(script)
    if has_source:
        pkg=src/'registry_absent_probe';pkg.mkdir();(pkg/'__init__.py').write_text('') ; (pkg/'child.py').write_text('marker="local"\n')
    refs={v:run([p,'-BS',entry],src) for v,p in cp.items()}
    ref=refs['3.12'];assert equal(*refs.values()) and ref.returncode==0 and not ref.stderr,(name,refs)
    jit=run([cli,'--native','run',entry],src)
    out=src/'out';build=run([cli,'--native',entry,'--mode','standalone','-o',out],src)
    data={'reference':obs(ref),'jit':obs(jit),'build':obs(build),'jit_matches':equal(jit,ref)}
    dump(name,data);print('ORDINARY_AUTHORITY_BUILD',name,data,flush=True)
    if build.returncode==0:
        dist=out/'main.dist';layout=application_layout(dist,require_canonical=True);layout.check_public_root(dist/'main')
        manifest=json.loads(layout.manifest.read_text(),object_pairs_hook=no_duplicate_keys)
        files=check_artifacts(dist,manifest['artifacts'],layout.relative_manifest,allow_omitted=True)
        digests={p:sha(v) for p,v in files.items()}
        moved=case/'moved & relocated';shutil.copytree(dist,moved);shutil.rmtree(src);assert not src.exists()
        lay=application_layout(moved,require_canonical=True);fl=check_artifacts(moved,manifest['artifacts'],lay.relative_manifest,allow_omitted=True)
        assert {k:sha(v) for k,v in fl.items()}==digests
        cwd=case/'execution';cwd.mkdir();tmp=case/'tmp';tmp.mkdir();home=case/'home';home.mkdir()
        if name=='absent':
            pkg=cwd/'registry_absent_probe';pkg.mkdir();(pkg/'__init__.py').write_text('');(pkg/'child.py').write_text('marker="late external"\n')
        actual=run([moved/'main'],cwd,{'PATH':'','HOME':str(home),'TMPDIR':str(tmp),'TEMP':str(tmp),'TMP':str(tmp),'LC_ALL':'C.UTF-8','PYTHONHOME':'/absent','PYTHONPATH':'/absent','DOTNET_ROOT':'/absent','LD_DEBUG':'libs','LD_DEBUG_OUTPUT':str(case/'ld')})
        log,=list(case.glob('ld.*'));trace=log.read_bytes();assert trace and not re.search(rb'libpython|RyuPy[.]CPython|libcoreclr|libhostfxr',trace,re.I)
        (receipts/(name+'-loader.txt')).write_bytes(trace)
        data.update(moved=obs(actual),moved_matches=equal(actual,ref),late_external=name=='absent',empty_tmp=not list(tmp.iterdir()))
    dump(name,data);results[name]=data;print('ORDINARY_AUTHORITY_RESULT',name,data,flush=True)
dump('controls',results)
# Ordinary late external and pre-existing hard-source behavior must be proven. Alias may be unsupported
# by the exact baseline; record raw difference, never turn it into equal CP or proof of safety.
assert all(results[n].get('jit_matches') and results[n].get('moved_matches') and results[n].get('empty_tmp') for n in ('absent','hard_present')),results
